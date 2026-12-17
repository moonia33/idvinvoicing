<script lang="ts">
	import { onMount } from 'svelte';
	import { resolve } from '$app/paths';
	import { api } from '#lib/api';
	import type { TaxBreakdown, TaxCandidate, TaxKind, TaxPayments } from '#lib/types';
	import { fmtDate, fmtEur } from '#lib/format';
	import { confirmManualTax, TAX_LABELS, taxFromTransfer } from '#lib/taxPayments';
	import { Button } from '#lib/components/ui/button';
	import { Input } from '#lib/components/ui/input';
	import * as Card from '#lib/components/ui/card';
	import * as Select from '#lib/components/ui/select';
	import * as Table from '#lib/components/ui/table';
	import * as Dialog from '#lib/components/ui/dialog';
	import { Badge } from '#lib/components/ui/badge';
	import { Label } from '#lib/components/ui/label';
	import { Download, Plus } from '@lucide/svelte';

	const now = new Date();
	let year = $state(now.getFullYear());
	let month = $state('auto'); // 'auto' arba 1-12
	let t = $state<TaxBreakdown | null>(null);
	let payments = $state<TaxPayments>({ entries: [], candidates: [] });

	async function load() {
		const m = month === 'auto' ? '' : `&months=${month}`;
		[t, payments] = await Promise.all([
			api<TaxBreakdown>(`/taxes/summary?year=${year}${m}`),
			api<TaxPayments>(`/taxes/payments?year=${year}`)
		]);
	}

	let regOpen = $state(false);
	let regError = $state('');
	let reg = $state({ kind: 'psd' as TaxKind, date: '', amount: '', description: '' });
	const regCandidates = $derived(payments.candidates.filter((c) => c.tax_kind === reg.kind));

	function openRegister(kind: TaxKind) {
		const today = new Date().toISOString().slice(0, 10);
		reg = { kind, date: today, amount: '', description: `${TAX_LABELS[kind]} įmoka` };
		regError = '';
		regOpen = true;
	}

	async function register(fn: () => Promise<unknown>) {
		regError = '';
		try {
			if ((await fn()) === null) return;
			regOpen = false;
			await load();
		} catch (err) {
			regError = err instanceof Error ? err.message : 'Klaida';
		}
	}

	const linkCandidate = (c: TaxCandidate) =>
		register(() =>
			taxFromTransfer(
				{ id: c.transfer_id, amount: c.amount, date: c.date },
				reg.kind,
				c.tax_year ?? year
			)
		);

	const saveManual = (e: SubmitEvent) => {
		e.preventDefault();
		return register(async () => {
			const confirmed = await confirmManualTax(reg.kind, reg.amount, reg.date);
			if (confirmed === null) return null;
			return api('/ledger/entries', {
				method: 'POST',
				body: {
					kind: 'expense',
					document_date: reg.date,
					paid_date: reg.date,
					amount_original: reg.amount,
					description: reg.description,
					tax_kind: reg.kind,
					tax_year: year,
					deductible: reg.kind !== 'gpm',
					confirm_duplicate: confirmed
				}
			});
		});
	};

	onMount(load);

	const METHOD_LABELS: Record<string, string> = {
		pct30: '30% pajamų',
		actual: 'Faktinės išlaidos'
	};
	const MONTH_NAMES = [
		'',
		'Sausis',
		'Vasaris',
		'Kovas',
		'Balandis',
		'Gegužė',
		'Birželis',
		'Liepa',
		'Rugpjūtis',
		'Rugsėjis',
		'Spalis',
		'Lapkritis',
		'Gruodis'
	];
</script>

<div class="mb-6 flex flex-wrap items-center justify-between gap-3">
	<h1 class="text-2xl font-semibold">Mokesčiai</h1>
	<div class="flex flex-wrap items-center gap-3">
		<Input type="number" class="w-24" bind:value={year} onchange={load} min="2000" />
		<Select.Root
			type="single"
			value={month}
			onValueChange={(v) => {
				month = v;
				load();
			}}
		>
			<Select.Trigger class="w-40">
				{month === 'auto' ? `Auto (${now.getMonth() + 1} mėn.)` : `${month} mėn.`}
			</Select.Trigger>
			<Select.Content>
				<Select.Item value="auto" label="Auto">Auto (einamasis mėn.)</Select.Item>
				{#each Array.from({ length: 12 }, (_, i) => i + 1) as m (m)}
					<Select.Item value={String(m)} label="{m} mėn.">{MONTH_NAMES[m]}</Select.Item>
				{/each}
			</Select.Content>
		</Select.Root>
		<Button variant="outline" href="/api/v1/reports/taxes.xlsx?year={year}" target="_blank">
			<Download class="size-4" /> Excel
		</Button>
		<Button variant="outline" href="/api/v1/reports/journal.xlsx?year={year}" target="_blank">
			<Download class="size-4" /> Žurnalas (Excel)
		</Button>
	</div>
</div>

{#if t}
	{#each t.warnings as w (w)}
		<p class="mb-3 rounded-md bg-amber-50 px-3 py-2 text-sm text-amber-800">{w}</p>
	{/each}
	<p class="mb-4 text-sm text-muted-foreground">
		Skaičiuojama už {t.months}
		{t.months === 1 ? 'mėnesį' : 'mėnesius'} ({t.year} m.)
	</p>

	<div class="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-5">
		<Card.Root
			><Card.Content class="pt-4"
				><div class="text-xs text-muted-foreground">Pajamos</div>
				<div class="text-xl font-semibold">{fmtEur(t.income_total)}</div></Card.Content
			></Card.Root
		>
		<Card.Root
			><Card.Content class="pt-4"
				><div class="text-xs text-muted-foreground">
					Atskaitymai ({METHOD_LABELS[t.deductions_method]})
				</div>
				<div class="text-xl font-semibold">{fmtEur(t.deductions_applied)}</div></Card.Content
			></Card.Root
		>
		<Card.Root
			><Card.Content class="pt-4"
				><div class="text-xs text-muted-foreground">Apmokestinamosios pajamos</div>
				<div class="text-xl font-semibold">{fmtEur(t.taxable_income)}</div>
				<div class="mt-1 text-xs text-muted-foreground">AP – mokesčių bazė</div></Card.Content
			></Card.Root
		>
		<Card.Root
			><Card.Content class="pt-4"
				><div class="text-xs text-muted-foreground">Mokesčiai iš viso</div>
				<div class="text-xl font-semibold">{fmtEur(t.total)}</div>
				<div class="mt-1 text-xs text-muted-foreground">
					Sumokėta {fmtEur(t.paid_total)} · Liko {fmtEur(t.remaining_total)}
				</div></Card.Content
			></Card.Root
		>
		<Card.Root
			><Card.Content class="pt-4"
				><div class="text-xs text-muted-foreground">Grynas uždarbis</div>
				<div class="text-xl font-semibold">{fmtEur(t.net_earning)}</div>
				<div class="mt-1 text-xs text-muted-foreground">
					Pajamos{t.deductions_method === 'actual' ? ' − išlaidos' : ''} − mokesčiai
				</div></Card.Content
			></Card.Root
		>
	</div>

	{#if t.recommended_deductions_method !== t.deductions_method}
		<p class="mt-4 rounded-md bg-blue-50 px-3 py-2 text-sm text-blue-800">
			Rekomendacija: naudoti „{METHOD_LABELS[t.recommended_deductions_method]}“ atskaitymus – tai
			palankiau.
		</p>
	{/if}

	<div class="mt-4 grid grid-cols-1 gap-4 lg:grid-cols-3">
		{#each [{ kind: 'gpm' as const, line: t.gpm }, { kind: 'vsd' as const, line: t.vsd }, { kind: 'psd' as const, line: t.psd }] as item (item.kind)}
			{@const paid = payments.entries.filter((p) => p.tax_kind === item.kind)}
			{@const waiting = payments.candidates.filter((c) => c.tax_kind === item.kind).length}
			<Card.Root>
				<Card.Header>
					<Card.Title class="text-base">{TAX_LABELS[item.kind]}</Card.Title>
					<Card.Action>
						<Button variant="outline" size="sm" onclick={() => openRegister(item.kind)}>
							<Plus class="size-4" /> Registruoti įmoką
						</Button>
					</Card.Action>
				</Card.Header>
				<Card.Content class="space-y-1 text-sm">
					<div class="flex justify-between">
						<span class="text-muted-foreground">Bazė</span><span>{fmtEur(item.line.base)}</span>
					</div>
					<div class="flex justify-between">
						<span class="text-muted-foreground">Tarifas</span><span
							>{(Number(item.line.rate) * 100).toFixed(2)}%</span
						>
					</div>
					<div class="flex justify-between font-semibold">
						<span>Apskaičiuota</span><span>{fmtEur(item.line.amount)}</span>
					</div>
					<div class="flex justify-between">
						<span class="text-muted-foreground">Sumokėta</span><span>{fmtEur(item.line.paid)}</span>
					</div>
					<div class="flex justify-between font-semibold">
						<span>Liko mokėti</span><span>{fmtEur(item.line.remaining)}</span>
					</div>
					{#if item.line.note}<p class="pt-1 text-xs text-muted-foreground">
							{item.line.note}
						</p>{/if}
					{#if paid.length || waiting}
						<div class="mt-3 space-y-1 border-t pt-3">
							<div class="text-xs text-muted-foreground">Įmokos už {year} m.</div>
							{#each paid as p (p.id)}
								<div class="flex items-center justify-between gap-2">
									<span>{fmtDate(p.paid_date)}</span>
									<span class="flex items-center gap-2">
										{#if p.transfer_id}
											<a href={resolve('/payments/[id]', { id: String(p.transfer_id) })}
												><Badge variant="secondary">bankas</Badge></a
											>
										{:else}
											<Badge variant="outline">ranka</Badge>
										{/if}
										{fmtEur(p.amount_eur)}
									</span>
								</div>
							{/each}
							{#if waiting}
								<button
									type="button"
									class="text-xs text-amber-700 underline"
									onclick={() => openRegister(item.kind)}
									>Nesusietų banko mokėjimų: {waiting}</button
								>
							{/if}
						</div>
					{/if}
				</Card.Content>
			</Card.Root>
		{/each}
	</div>

	{#if t.monthly.length}
		<Card.Root class="mt-4">
			<Card.Header><Card.Title class="text-base">Mėnesių suvestinė</Card.Title></Card.Header>
			<Card.Content class="p-0">
				<Table.Root>
					<Table.Header>
						<Table.Row>
							<Table.Head>Mėnuo</Table.Head>
							<Table.Head class="text-right">Pajamos</Table.Head>
							<Table.Head class="text-right">Apmokest. pajamos</Table.Head>
							<Table.Head class="text-right">VSD įmoka</Table.Head>
							<Table.Head class="text-right">PSD įmoka</Table.Head>
						</Table.Row>
					</Table.Header>
					<Table.Body>
						{#each t.monthly as m (m.month)}
							<Table.Row>
								<Table.Cell>{MONTH_NAMES[m.month]}</Table.Cell>
								<Table.Cell class="text-right">{fmtEur(m.income)}</Table.Cell>
								<Table.Cell class="text-right">{fmtEur(m.taxable_income)}</Table.Cell>
								<Table.Cell class="text-right">{fmtEur(m.vsd)}</Table.Cell>
								<Table.Cell class="text-right">{fmtEur(m.psd)}</Table.Cell>
							</Table.Row>
						{/each}
					</Table.Body>
				</Table.Root>
				<p class="px-4 pt-1 pb-3 text-xs text-muted-foreground">
					VSD – tik nuo faktinių AP (minimumo nėra); PSD nedraustiems kitur – minimumas nuo MMA kas
					mėn., metų gale perskaičiuojama nuo 90 % AP.
				</p>
			</Card.Content>
		</Card.Root>
	{/if}
{:else}
	<p class="text-muted-foreground">Kraunama…</p>
{/if}

<Dialog.Root bind:open={regOpen}>
	<Dialog.Content class="sm:max-w-lg">
		<Dialog.Header>
			<Dialog.Title>{TAX_LABELS[reg.kind]} įmoka už {year} m.</Dialog.Title>
			<Dialog.Description>
				Gavėjas – {reg.kind === 'gpm' ? 'VMI' : 'Sodra'}. Jei mokėjote iš importuotos sąskaitos,
				susiekite banko mokėjimą – tada įmoka nebus įskaityta du kartus.
			</Dialog.Description>
		</Dialog.Header>
		{#if regCandidates.length}
			<div class="space-y-2">
				<div class="text-sm font-medium">Nesusieti banko mokėjimai</div>
				{#each regCandidates as c (c.transfer_id)}
					<div
						class="flex flex-wrap items-center justify-between gap-2 rounded-md border px-3 py-2 text-sm"
					>
						<div class="min-w-0">
							<div>
								{fmtDate(c.date)} · {fmtEur(c.amount)}{c.tax_year ? ` · už ${c.tax_year} m.` : ''}
							</div>
							<div class="truncate text-xs text-muted-foreground">
								{c.counterparty_name}{c.reference ? ` – ${c.reference}` : ''}
							</div>
						</div>
						<Button size="sm" onclick={() => linkCandidate(c)}>Susieti</Button>
					</div>
				{/each}
			</div>
		{/if}
		<form onsubmit={saveManual} class="space-y-3">
			<div class="text-sm font-medium">
				{regCandidates.length ? 'Arba įveskite ranka' : 'Įveskite įmoką'}
			</div>
			<div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
				<div class="space-y-1.5">
					<Label for="reg-date">Mokėjimo data *</Label>
					<Input id="reg-date" type="date" bind:value={reg.date} required />
				</div>
				<div class="space-y-1.5">
					<Label for="reg-amount">Suma, EUR *</Label>
					<Input
						id="reg-amount"
						type="number"
						step="0.01"
						min="0.01"
						bind:value={reg.amount}
						required
					/>
				</div>
			</div>
			<div class="space-y-1.5">
				<Label for="reg-desc">Aprašymas</Label>
				<Input id="reg-desc" bind:value={reg.description} maxlength={300} />
			</div>
			{#if regError}<p class="text-sm text-destructive">{regError}</p>{/if}
			<Dialog.Footer>
				<Button type="submit">Išsaugoti</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>
