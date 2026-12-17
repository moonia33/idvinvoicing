<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { api } from '#lib/api';
	import type { Contact, Invoice, InvoiceSeries, Service } from '#lib/types';
	import { fmtEur } from '#lib/format';
	import { emptyLine, linesTotal, toLinePayload, type EditorLine } from '#lib/recurring';
	import LineEditor from '#lib/components/LineEditor.svelte';
	import { Button } from '#lib/components/ui/button';
	import { Input } from '#lib/components/ui/input';
	import { Label } from '#lib/components/ui/label';
	import * as Card from '#lib/components/ui/card';
	import * as Select from '#lib/components/ui/select';
	import * as Dialog from '#lib/components/ui/dialog';
	import { Textarea } from '#lib/components/ui/textarea';
	import { Plus } from '@lucide/svelte';

	let clients = $state<Contact[]>([]);
	let services = $state<Service[]>([]);
	let seriesList = $state<InvoiceSeries[]>([]);
	let series = $state('');
	let clientId = $state('');
	let issueDate = $state(new Date().toISOString().slice(0, 10));
	let dueDate = $state('');
	let issueNow = $state(true);
	let nextNumber = $state('');
	let notes = $state('');
	let lines = $state<EditorLine[]>([emptyLine()]);
	let error = $state('');
	let dialogError = $state('');
	let saving = $state(false);

	// quick-create
	let clientDialog = $state(false);
	let clientForm = $state({ name: '', code: '', vat_code: '', email: '', address: '' });

	onMount(async () => {
		[clients, services, seriesList] = await Promise.all([
			api<Contact[]>('/clients'),
			api<Service[]>('/services?usage=sale'),
			api<InvoiceSeries[]>('/invoice-series')
		]);
		series = seriesList.find((s) => s.is_default)?.code ?? (seriesList[0]?.code || 'SF');
	});

	$effect(() => {
		const y = issueDate.slice(0, 4);
		api<{ full_number: string }>(`/invoices/next-number?year=${y}&series=${series}`)
			.then((r) => (nextNumber = r.full_number))
			.catch(() => (nextNumber = ''));
	});

	let total = $derived(linesTotal(lines));

	async function createClient(e: SubmitEvent) {
		e.preventDefault();
		dialogError = '';
		try {
			const c = await api<Contact>('/clients', { method: 'POST', body: clientForm });
			clients = [...clients, c];
			clientId = String(c.id);
			clientDialog = false;
			clientForm = { name: '', code: '', vat_code: '', email: '', address: '' };
		} catch (err) {
			dialogError = err instanceof Error ? err.message : 'Klaida';
		}
	}

	async function save(e: SubmitEvent) {
		e.preventDefault();
		error = '';
		saving = true;
		try {
			const inv = await api<Invoice>('/invoices', {
				method: 'POST',
				body: {
					client_id: Number(clientId),
					due_date: dueDate || null,
					notes,
					lines: toLinePayload(lines)
				}
			});
			if (issueNow) {
				await api(`/invoices/${inv.id}/issue`, {
					method: 'POST',
					body: { issue_date: issueDate, due_date: dueDate || null, series }
				});
			}
			goto(resolve('/invoices/[id]', { id: String(inv.id) }));
		} catch (err) {
			error = err instanceof Error ? err.message : 'Klaida';
			saving = false;
		}
	}
</script>

<div class="mb-6 flex items-center gap-3">
	<Button variant="ghost" href={resolve('/invoices')}>← Atgal</Button>
	<h1 class="text-2xl font-semibold">Nauja sąskaita</h1>
	{#if nextNumber}<span class="text-sm text-muted-foreground">Nr.: {nextNumber}</span>{/if}
</div>

<form onsubmit={save}>
	<Card.Root class="mx-auto max-w-3xl">
		<Card.Content class="space-y-5 pt-6">
			<div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
				<div class="space-y-1.5">
					<Label>Klientas *</Label>
					<div class="flex gap-2">
						<Select.Root type="single" bind:value={clientId}>
							<Select.Trigger class="w-full">
								{clients.find((c) => String(c.id) === clientId)?.name ?? 'Pasirinkite'}
							</Select.Trigger>
							<Select.Content>
								{#each clients as c (c.id)}
									<Select.Item value={String(c.id)} label={c.name}>{c.name}</Select.Item>
								{/each}
								{#if clients.length === 0}
									<div class="px-3 py-2 text-sm text-muted-foreground">
										Klientų nėra – sukurkite mygtuku „+“
									</div>
								{/if}
							</Select.Content>
						</Select.Root>
						<Button
							variant="outline"
							size="icon"
							type="button"
							onclick={() => ((dialogError = ''), (clientDialog = true))}
							title="Naujas klientas"
						>
							<Plus class="size-4" />
						</Button>
					</div>
				</div>
				<div class="grid grid-cols-1 gap-2 sm:grid-cols-3">
					<div class="space-y-1.5">
						<Label>Serija</Label>
						<Select.Root type="single" bind:value={series} disabled={!issueNow}>
							<Select.Trigger class="w-full">{series || 'SF'}</Select.Trigger>
							<Select.Content>
								{#each seriesList as s (s.id)}
									<Select.Item value={s.code} label={s.code}>
										{s.code}{s.is_default ? ' (numatytoji)' : ''}
									</Select.Item>
								{/each}
							</Select.Content>
						</Select.Root>
					</div>
					<div class="space-y-1.5">
						<Label>Sąskaitos data</Label>
						<Input type="date" bind:value={issueDate} disabled={!issueNow} />
					</div>
					<div class="space-y-1.5">
						<Label>Apmokėti iki</Label>
						<Input type="date" bind:value={dueDate} />
					</div>
				</div>
			</div>

			<div>
				<Label class="mb-2 block">Eilutės *</Label>
				<LineEditor bind:lines bind:services />
			</div>

			<div class="space-y-1.5">
				<Label>Pastabos</Label>
				<Textarea bind:value={notes} rows={2} />
			</div>

			<div class="flex flex-wrap items-center justify-between gap-3 border-t pt-4">
				<label class="flex items-center gap-2 text-sm">
					<input type="checkbox" bind:checked={issueNow} /> Išrašyti iš karto (suteikti numerį)
				</label>
				<span class="text-lg font-semibold">Iš viso: {fmtEur(total)}</span>
				<Button type="submit" disabled={saving || !clientId}>
					{saving ? 'Saugoma…' : issueNow ? 'Išrašyti sąskaitą' : 'Sukurti juodraštį'}
				</Button>
			</div>
			{#if error}<p class="text-sm text-destructive">{error}</p>{/if}
		</Card.Content>
	</Card.Root>
</form>

<Dialog.Root bind:open={clientDialog}>
	<Dialog.Content>
		<Dialog.Header><Dialog.Title>Naujas klientas</Dialog.Title></Dialog.Header>
		<form onsubmit={createClient} class="space-y-3">
			<div class="space-y-1.5">
				<Label>Pavadinimas *</Label><Input bind:value={clientForm.name} required />
			</div>
			<div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
				<div class="space-y-1.5"><Label>Kodas</Label><Input bind:value={clientForm.code} /></div>
				<div class="space-y-1.5">
					<Label>PVM kodas</Label><Input bind:value={clientForm.vat_code} />
				</div>
			</div>
			<div class="space-y-1.5">
				<Label>El. paštas</Label><Input type="email" bind:value={clientForm.email} />
			</div>
			{#if dialogError}<p class="text-sm text-destructive">{dialogError}</p>{/if}
			<Dialog.Footer><Button type="submit">Sukurti</Button></Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>
