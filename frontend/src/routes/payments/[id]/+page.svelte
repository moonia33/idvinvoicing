<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { api } from '#lib/api';
	import type {
		Contact,
		OpenDocument,
		PaymentMethod,
		Service,
		TaxKind,
		Transfer
	} from '#lib/types';
	import { TAX_LABELS, paymentContacts, taxFromTransfer } from '#lib/taxPayments';
	import {
		fmtMoney,
		fmtDate,
		PAYMENT_METHODS,
		TRANSFER_DIRECTIONS,
		TRANSFER_STATUS_LABELS,
		TRANSFER_STATUS_VARIANTS,
		DOC_TYPE_LABELS,
		PURCHASE_DOC_TYPES
	} from '#lib/format';
	import { fromCents, queryString, toCents } from '#lib/allocate';
	import { Button } from '#lib/components/ui/button';
	import { Badge } from '#lib/components/ui/badge';
	import { Input } from '#lib/components/ui/input';
	import { Label } from '#lib/components/ui/label';
	import * as Card from '#lib/components/ui/card';
	import * as Dialog from '#lib/components/ui/dialog';
	import * as Select from '#lib/components/ui/select';
	import * as Table from '#lib/components/ui/table';
	import { Trash2 } from '@lucide/svelte';

	const id = page.params.id;
	let t = $state<Transfer | null>(null);
	let contacts = $state<Contact[]>([]);
	let docs = $state<OpenDocument[]>([]);
	let amounts = $state<Record<string, string>>({});
	let allDocs = $state(false);
	let form = $state({
		date: '',
		amount: '',
		method: 'bank' as PaymentMethod,
		counterparty_id: '',
		counterparty_name: '',
		counterparty_iban: '',
		reference: '',
		note: '',
		doc_number: '',
		ignored: false
	});
	let error = $state('');
	let saved = $state(false);
	let services = $state<Service[]>([]);
	let inv = $state({ client_id: '', service_id: '' });
	const contactName = (cid: string) =>
		contacts.find((c) => String(c.id) === cid)?.name ?? 'Pasirinkite klientą';
	const serviceName = (sid: string) =>
		services.find((s) => String(s.id) === sid)?.name ?? 'Pasirinkite paslaugą';

	function pickClient(cid: string) {
		const c = contacts.find((x) => String(x.id) === cid);
		inv = { client_id: cid, service_id: c?.default_service_id ? String(c.default_service_id) : '' };
	}

	const createInvoice = (issue: boolean) =>
		run(() =>
			api<Transfer>(`/transfers/${id}/invoice`, {
				method: 'POST',
				body: {
					client_id: inv.client_id ? Number(inv.client_id) : null,
					service_id: inv.service_id ? Number(inv.service_id) : null,
					issue
				}
			})
		);

	const key = (d: OpenDocument) => `${d.kind}-${d.id}`;

	let tax = $state({ kind: '' as '' | TaxKind, year: '' });
	const registerTax = () =>
		run(async () => {
			if (!t || !tax.kind) return;
			const res = await taxFromTransfer(t, tax.kind, Number(tax.year) || null);
			return res ?? undefined;
		});

	const LEGAL_FORMS = /^(UAB|AB|MB|IĮ|VŠĮ|ŽŪB|KB|TŪB)$/u;
	const prettyName = (n: string) =>
		n === n.toUpperCase()
			? n
					.split(/\s+/)
					.map((w) => (LEGAL_FORMS.test(w) ? w : w.charAt(0) + w.slice(1).toLocaleLowerCase('lt')))
					.join(' ')
			: n;

	let newContact = $state({ open: false, name: '', code: '', email: '' });
	const contactRole = () => (t?.direction === 'out' ? 'tiekėją' : 'klientą');
	const canCreateContact = () => !!t && !t.counterparty_id && !!t.counterparty_name;

	function openNewContact() {
		error = '';
		newContact = {
			open: true,
			name: prettyName(t?.counterparty_name.trim() ?? ''),
			code: '',
			email: ''
		};
	}

	async function createContact(e: SubmitEvent) {
		e.preventDefault();
		const unsaved = { ...form };
		await run(() =>
			api<Transfer>(`/transfers/${id}/counterparty`, {
				method: 'POST',
				body: {
					name: newContact.name,
					code: newContact.code,
					email: newContact.email,
					iban: unsaved.counterparty_iban
				}
			})
		);
		if (error) return;
		// Neišsaugoti formos pakeitimai išlaikomi, keičiasi tik kontragentas.
		form = { ...unsaved, counterparty_id: t?.counterparty_id ? String(t.counterparty_id) : '' };
		newContact.open = false;
		contacts = await paymentContacts(t?.direction === 'out' ? 'out' : 'in');
		if (t?.direction === 'in' && t.counterparty_id) pickClient(String(t.counterparty_id));
	}

	function fill(x: Transfer) {
		t = x;
		tax = { kind: x.tax_kind_hint, year: x.tax_year_hint ? String(x.tax_year_hint) : '' };
		form = {
			date: x.date,
			amount: x.amount,
			method: x.method,
			counterparty_id: x.counterparty_id ? String(x.counterparty_id) : '',
			counterparty_name: x.counterparty_name,
			counterparty_iban: x.counterparty_iban,
			reference: x.reference,
			note: x.note,
			doc_number: x.doc_number,
			ignored: x.ignored
		};
	}

	async function loadDocs() {
		if (!t || t.ignored || toCents(t.unallocated) <= 0) {
			docs = [];
			return;
		}
		const qs = queryString({
			direction: t.direction,
			counterparty_id: allDocs ? '' : t.counterparty_id
		});
		const list = await api<OpenDocument[]>(`/transfers/open-documents${qs}`);
		docs = list.filter((d) => d.currency === t!.currency);
		const left = toCents(t.unallocated);
		amounts = Object.fromEntries(
			docs.map((d) => [key(d), fromCents(Math.min(left, toCents(d.remaining)))])
		);
	}

	async function load() {
		fill(await api<Transfer>(`/transfers/${id}`));
		await loadDocs();
	}

	async function run(fn: () => Promise<Transfer | void>) {
		error = '';
		saved = false;
		try {
			const res = await fn();
			if (res) fill(res);
			await loadDocs();
		} catch (err) {
			error = err instanceof Error ? err.message : 'Klaida';
		}
	}

	const recipientChanged = () =>
		t?.source !== 'import' &&
		!!form.counterparty_id &&
		form.counterparty_id !== String(t?.counterparty_id ?? '');

	async function save(e: SubmitEvent) {
		e.preventDefault();
		await run(() =>
			api<Transfer>(`/transfers/${id}`, {
				method: 'PUT',
				body: {
					...form,
					// Ranka įvestame mokėjime pakeitus kontragentą senas laisvas pavadinimas išvalomas.
					counterparty_name: recipientChanged() ? '' : form.counterparty_name,
					counterparty_id: form.counterparty_id ? Number(form.counterparty_id) : null
				}
			})
		);
		if (!error) saved = true;
	}

	const allocate = (d: OpenDocument) =>
		run(() =>
			api<Transfer>(`/transfers/${id}/allocations`, {
				method: 'POST',
				body: {
					[d.kind === 'invoice' ? 'invoice_id' : 'purchase_id']: d.id,
					amount: amounts[key(d)]
				}
			})
		);

	const unallocate = (kind: string, allocId: number) =>
		run(() =>
			api<Transfer>(`/transfers/${id}/allocations/${kind}/${allocId}`, { method: 'DELETE' })
		);

	async function remove() {
		if (!confirm('Ištrinti mokėjimą ir visus jo sudengimus?')) return;
		await api(`/transfers/${id}`, { method: 'DELETE' });
		goto(resolve('/payments'));
	}

	const docHref = (kind: string, docId: number) =>
		kind === 'invoice'
			? resolve('/invoices/[id]', { id: String(docId) })
			: resolve('/purchases/[id]', { id: String(docId) });

	onMount(async () => {
		await load();
		contacts = await paymentContacts(t?.direction === 'out' ? 'out' : 'in');
		if (t?.direction === 'in') {
			services = await api<Service[]>('/services?usage=sale');
			if (t.counterparty_id) pickClient(String(t.counterparty_id));
		}
	});
</script>

<div class="mb-6 flex flex-wrap items-center gap-3">
	<Button variant="ghost" href={resolve('/payments')}>← Mokėjimai</Button>
	{#if t}
		<h1 class="text-2xl font-semibold">
			{TRANSFER_DIRECTIONS[t.direction]}
			{fmtMoney(t.amount, t.currency)}
		</h1>
		<Badge variant={TRANSFER_STATUS_VARIANTS[t.status]}>{TRANSFER_STATUS_LABELS[t.status]}</Badge>
		{#if t.source === 'import'}<Badge variant="outline">Banko išrašas</Badge>{/if}
		<Button variant="ghost" size="icon" class="ml-auto" title="Ištrinti" onclick={remove}>
			<Trash2 class="size-4" />
		</Button>
	{/if}
</div>

{#if t}
	<div class="grid grid-cols-1 gap-4 lg:grid-cols-5">
		<form onsubmit={save} class="min-w-0 lg:col-span-2">
			<Card.Root>
				<Card.Content class="space-y-4 pt-6">
					<div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
						<div class="space-y-1.5">
							<Label for="date">Data</Label>
							<Input id="date" type="date" bind:value={form.date} required />
						</div>
						<div class="space-y-1.5">
							<Label for="amount">Suma ({t.currency})</Label>
							<Input
								id="amount"
								type="number"
								step="0.01"
								min="0.01"
								bind:value={form.amount}
								disabled={t.source === 'import'}
								required
							/>
						</div>
					</div>
					<div class="space-y-1.5">
						<Label>Būdas</Label>
						<Select.Root type="single" bind:value={form.method}>
							<Select.Trigger class="w-full">{PAYMENT_METHODS[form.method]}</Select.Trigger>
							<Select.Content>
								{#each Object.entries(PAYMENT_METHODS) as [v, label] (v)}
									<Select.Item value={v} {label}>{label}</Select.Item>
								{/each}
							</Select.Content>
						</Select.Root>
					</div>
					<div class="space-y-1.5">
						<Label>Kontragentas</Label>
						<Select.Root type="single" bind:value={form.counterparty_id}>
							<Select.Trigger class="w-full">
								<span class="truncate"
									>{contacts.find((c) => String(c.id) === form.counterparty_id)?.name ??
										'Nenurodyta'}</span
								>
							</Select.Trigger>
							<Select.Content>
								<Select.Item value="" label="Nenurodyta">Nenurodyta</Select.Item>
								{#each contacts as c (c.id)}
									<Select.Item value={String(c.id)} label={c.name}>{c.name}</Select.Item>
								{/each}
							</Select.Content>
						</Select.Root>
						{#if canCreateContact() && !form.counterparty_id}
							<Button type="button" variant="link" class="h-auto p-0" onclick={openNewContact}>
								+ Sukurti {contactRole()} iš banko duomenų
							</Button>
						{/if}
					</div>
					<div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
						{#if t.counterparty_name}
							<div class="min-w-0 space-y-1.5">
								<Label for="cpname">Pavadinimas banke</Label>
								<Input id="cpname" value={form.counterparty_name} readonly />
							</div>
						{/if}
						<div class="space-y-1.5">
							<Label for="iban">IBAN</Label>
							<Input id="iban" bind:value={form.counterparty_iban} maxlength={34} />
						</div>
					</div>
					<div class="space-y-1.5">
						<Label for="reference">Mokėjimo paskirtis</Label>
						<Input id="reference" bind:value={form.reference} maxlength={500} />
					</div>
					<div class="space-y-1.5">
						<Label for="note">Pastaba</Label>
						<Input id="note" bind:value={form.note} maxlength={200} />
					</div>
					<div class="space-y-1.5">
						<Label for="docnr">
							Mokėjimo dokumento nr.{#if t.doc_type}
								<span class="text-muted-foreground">
									({DOC_TYPE_LABELS[t.doc_type] ??
										PURCHASE_DOC_TYPES[t.doc_type] ??
										t.doc_type})</span
								>{/if}
						</Label>
						<Input id="docnr" bind:value={form.doc_number} maxlength={40} />
					</div>
					<label class="flex items-center gap-2 text-sm">
						<input
							type="checkbox"
							class="size-4"
							bind:checked={form.ignored}
							disabled={t.allocations.length > 0}
						/>
						Neapskaitoma (asmeninė operacija)
					</label>
					<div class="flex items-center justify-end gap-3">
						{#if saved}<span class="text-sm text-muted-foreground">Išsaugota</span>{/if}
						<Button type="submit">Išsaugoti</Button>
					</div>
				</Card.Content>
			</Card.Root>
		</form>

		<div class="min-w-0 space-y-4 lg:col-span-3">
			{#if error}<p class="text-sm text-destructive">{error}</p>{/if}
			<Card.Root>
				<Card.Header>
					<Card.Title class="text-base">Sudengta</Card.Title>
					<Card.Description>
						{fmtMoney(t.allocated_total, t.currency)} iš {fmtMoney(t.amount, t.currency)}, liko
						{fmtMoney(t.unallocated, t.currency)}
					</Card.Description>
				</Card.Header>
				<Table.Root>
					<Table.Body>
						{#each t.allocations as a (`${a.kind}-${a.id}`)}
							<Table.Row>
								<Table.Cell class="font-medium">
									<a class="hover:underline" href={docHref(a.kind, a.document_id)}
										>{a.document_label}</a
									>
									{#if a.doc_number}
										<span class="text-xs text-muted-foreground">({a.doc_number})</span>
									{/if}
								</Table.Cell>
								<Table.Cell class="text-right tabular-nums">
									{fmtMoney(a.amount, t.currency)}
								</Table.Cell>
								<Table.Cell class="w-10">
									<Button
										variant="ghost"
										size="icon"
										title="Panaikinti sudengimą"
										onclick={() => unallocate(a.kind, a.id)}
									>
										<Trash2 class="size-4" />
									</Button>
								</Table.Cell>
							</Table.Row>
						{/each}
						{#if t.allocations.length === 0}
							<Table.Row>
								<Table.Cell class="text-center text-muted-foreground">Nesudengta</Table.Cell>
							</Table.Row>
						{/if}
					</Table.Body>
				</Table.Root>
			</Card.Root>

			{#if t.ledger_entry_id}
				<Card.Root>
					<Card.Content class="flex flex-wrap items-center justify-between gap-3 pt-6 text-sm">
						<span>
							{t.ledger_label} –
							<a class="underline" href={resolve('/journal')}>žurnale</a>
						</span>
						<Button
							variant="outline"
							size="sm"
							onclick={() =>
								run(() => api<Transfer>(`/transfers/${t!.id}/ledger`, { method: 'DELETE' }))}
							>Pašalinti iš žurnalo</Button
						>
					</Card.Content>
				</Card.Root>
			{/if}

			{#if t.tax_kind_hint && !t.ledger_entry_id && toCents(t.unallocated) === toCents(t.amount)}
				<Card.Root>
					<Card.Header>
						<Card.Title class="text-base">Mokesčio įmoka</Card.Title>
						<Card.Description>
							Atpažinta kaip {tax.kind === 'gpm' ? 'VMI' : 'Sodros'} įmoka. Ji bus įtraukta į žurnalą
							ir Mokesčių puslapio „Sumokėta“.
						</Card.Description>
					</Card.Header>
					<Card.Content class="flex flex-wrap items-end gap-3">
						<div class="space-y-1.5">
							<Label>Mokestis</Label>
							<Select.Root type="single" bind:value={tax.kind}>
								<Select.Trigger class="w-28">{tax.kind ? TAX_LABELS[tax.kind] : '—'}</Select.Trigger
								>
								<Select.Content>
									{#each Object.entries(TAX_LABELS) as [v, l] (v)}
										<Select.Item value={v} label={l}>{l}</Select.Item>
									{/each}
								</Select.Content>
							</Select.Root>
						</div>
						<div class="space-y-1.5">
							<Label for="tax-year">Už metus</Label>
							<Input id="tax-year" type="number" class="w-28" bind:value={tax.year} min="2000" />
						</div>
						<Button onclick={registerTax}>Įtraukti įmoką</Button>
					</Card.Content>
				</Card.Root>
			{/if}

			{#if t.source_invoice_id}
				<Card.Root>
					<Card.Content class="pt-6 text-sm">
						Sąskaita iš šio mokėjimo:
						<a class="underline" href={docHref('invoice', t.source_invoice_id)}
							>{t.source_invoice_label}</a
						>
					</Card.Content>
				</Card.Root>
			{:else if t.can_invoice}
				<Card.Root>
					<Card.Header>
						<Card.Title class="text-base">Sukurti sąskaitą iš mokėjimo</Card.Title>
						<Card.Description>
							Suma {fmtMoney(t.amount, t.currency)}. Data – mokėjimo diena arba vėliausios serijos
							sąskaitos data.
						</Card.Description>
					</Card.Header>
					<Card.Content class="space-y-3">
						<div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
							<div class="space-y-1.5">
								<Label>Klientas</Label>
								<Select.Root type="single" value={inv.client_id} onValueChange={pickClient}>
									<Select.Trigger class="w-full">{contactName(inv.client_id)}</Select.Trigger>
									<Select.Content>
										{#each contacts as c (c.id)}
											<Select.Item value={String(c.id)} label={c.name}>{c.name}</Select.Item>
										{/each}
									</Select.Content>
								</Select.Root>
								{#if canCreateContact() && !inv.client_id}
									<Button type="button" variant="link" class="h-auto p-0" onclick={openNewContact}>
										+ Sukurti klientą iš banko duomenų
									</Button>
								{/if}
							</div>
							<div class="space-y-1.5">
								<Label>Paslauga</Label>
								<Select.Root type="single" bind:value={inv.service_id}>
									<Select.Trigger class="w-full">{serviceName(inv.service_id)}</Select.Trigger>
									<Select.Content>
										{#each services as s (s.id)}
											<Select.Item value={String(s.id)} label={s.name}>{s.name}</Select.Item>
										{/each}
									</Select.Content>
								</Select.Root>
							</div>
						</div>
						<div class="flex flex-wrap gap-2">
							<Button
								variant="outline"
								disabled={!inv.client_id || !inv.service_id}
								onclick={() => createInvoice(false)}>Sukurti juodraštį</Button
							>
							<Button
								disabled={!inv.client_id || !inv.service_id}
								onclick={() => createInvoice(true)}>Išrašyti ir sudengti</Button
							>
						</div>
					</Card.Content>
				</Card.Root>
			{/if}

			{#if !t.ignored && !t.ledger_entry_id && toCents(t.unallocated) > 0}
				<Card.Root>
					<Card.Header>
						<Card.Title class="text-base">
							Neapmokėti {t.direction === 'in' ? 'sąskaitos' : 'pirkimai'}
						</Card.Title>
						{#if t.counterparty_id}
							<Card.Action>
								<label class="flex items-center gap-2 text-sm">
									<input
										type="checkbox"
										class="size-4"
										bind:checked={allDocs}
										onchange={loadDocs}
									/>
									Visų kontragentų
								</label>
							</Card.Action>
						{/if}
					</Card.Header>
					<Table.Root>
						<Table.Body>
							{#each docs as d (key(d))}
								<Table.Row>
									<Table.Cell class="font-medium">{d.label}</Table.Cell>
									<Table.Cell>{d.counterparty_name}</Table.Cell>
									<Table.Cell class="whitespace-nowrap">{fmtDate(d.date)}</Table.Cell>
									<Table.Cell class="text-right tabular-nums">
										{fmtMoney(d.remaining, d.currency)}
									</Table.Cell>
									<Table.Cell class="w-32">
										<Input
											type="number"
											step="0.01"
											min="0.01"
											class="text-right"
											aria-label={`Suma ${d.label}`}
											bind:value={amounts[key(d)]}
										/>
									</Table.Cell>
									<Table.Cell class="w-24">
										<Button size="sm" onclick={() => allocate(d)}>Sudengti</Button>
									</Table.Cell>
								</Table.Row>
							{/each}
							{#if docs.length === 0}
								<Table.Row>
									<Table.Cell class="text-center text-muted-foreground">
										Neapmokėtų dokumentų nėra
									</Table.Cell>
								</Table.Row>
							{/if}
						</Table.Body>
					</Table.Root>
				</Card.Root>
			{/if}
		</div>
	</div>
{/if}

<Dialog.Root bind:open={newContact.open}>
	<Dialog.Content>
		<Dialog.Header>
			<Dialog.Title>Naujas {contactRole()}</Dialog.Title>
			<Dialog.Description>
				IBAN {form.counterparty_iban || '—'} bus įsimintas, kad kiti mokėjimai būtų atpažinti.
			</Dialog.Description>
		</Dialog.Header>
		<form onsubmit={createContact} class="min-w-0 space-y-3">
			<div class="space-y-1.5">
				<Label for="nc-name">Vardas, pavardė / pavadinimas *</Label>
				<Input id="nc-name" bind:value={newContact.name} maxlength={200} required />
			</div>
			<div class="space-y-1.5">
				<Label for="nc-code">Asmens / įmonės kodas</Label>
				<Input id="nc-code" bind:value={newContact.code} maxlength={50} />
			</div>
			<div class="space-y-1.5">
				<Label for="nc-email">El. paštas</Label>
				<Input id="nc-email" type="email" bind:value={newContact.email} maxlength={254} />
			</div>
			{#if error}<p class="text-sm text-destructive">{error}</p>{/if}
			<Dialog.Footer>
				<Button type="submit">Sukurti</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>
