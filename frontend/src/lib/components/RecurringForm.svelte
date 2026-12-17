<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { api } from '#lib/api';
	import type { Contact, Invoice, InvoiceSeries, RecurringTemplate, Service } from '#lib/types';
	import { fmtDate, fmtEur, FREQ_LABELS } from '#lib/format';
	import {
		daysBetween,
		emptyLine,
		linesTotal,
		nextRunFrom,
		toEditorLines,
		toLinePayload,
		type EditorLine
	} from '#lib/recurring';
	import LineEditor from '#lib/components/LineEditor.svelte';
	import { Button } from '#lib/components/ui/button';
	import { Input } from '#lib/components/ui/input';
	import { Label } from '#lib/components/ui/label';
	import * as Card from '#lib/components/ui/card';
	import * as Select from '#lib/components/ui/select';
	import { Textarea } from '#lib/components/ui/textarea';

	let {
		templateId = null,
		fromInvoiceId = null
	}: {
		templateId?: number | null;
		fromInvoiceId?: number | null;
	} = $props();

	const today = new Date().toISOString().slice(0, 10);

	let clients = $state<Contact[]>([]);
	let services = $state<Service[]>([]);
	let seriesList = $state<InvoiceSeries[]>([]);
	let form = $state({
		client_id: '',
		series: '',
		frequency: 'monthly',
		next_run_date: today,
		end_date: '',
		due_days: '14',
		active: true,
		auto_send: false,
		email_to: '',
		notes: ''
	});
	let lines = $state<EditorLine[]>([emptyLine()]);
	let sourceNumber = $state('');
	let loadedNextRun = $state<string | null>(null);
	let loaded = $state(false);
	let error = $state('');
	let saving = $state(false);

	let client = $derived(clients.find((c) => String(c.id) === form.client_id));
	let total = $derived(linesTotal(lines));

	onMount(async () => {
		try {
			[clients, services, seriesList] = await Promise.all([
				api<Contact[]>('/clients'),
				api<Service[]>('/services?usage=sale'),
				api<InvoiceSeries[]>('/invoice-series')
			]);
			form.series = seriesList.find((s) => s.is_default)?.code ?? (seriesList[0]?.code || '');
			if (templateId) {
				const t = await api<RecurringTemplate>(`/recurring/${templateId}`);
				form = {
					client_id: String(t.client.id),
					series: t.series,
					frequency: t.frequency,
					next_run_date: t.next_run_date,
					end_date: t.end_date ?? '',
					due_days: String(t.due_days),
					active: t.active,
					auto_send: t.auto_send,
					email_to: t.email_to,
					notes: t.notes
				};
				loadedNextRun = t.next_run_date;
				lines = toEditorLines(t.lines, services);
			} else if (fromInvoiceId) {
				const inv = await api<Invoice>(`/invoices/${fromInvoiceId}`);
				sourceNumber = inv.full_number ?? 'juodraščio';
				form.client_id = String(inv.client.id);
				if (seriesList.some((s) => s.code === inv.series)) form.series = inv.series;
				form.notes = inv.notes;
				if (inv.issue_date) {
					form.next_run_date = nextRunFrom(inv.issue_date, 1, today);
					if (inv.due_date) {
						form.due_days = String(Math.max(0, daysBetween(inv.issue_date, inv.due_date)));
					}
				}
				lines = toEditorLines(inv.lines, services);
			}
		} catch (err) {
			error = err instanceof Error ? err.message : 'Klaida';
		}
		loaded = true;
	});

	async function save(e: SubmitEvent) {
		e.preventDefault();
		error = '';
		saving = true;
		const body = {
			client_id: Number(form.client_id),
			series: form.series,
			frequency: form.frequency,
			next_run_date: form.next_run_date,
			end_date: form.end_date || null,
			due_days: Number(form.due_days || 0),
			active: form.active,
			auto_send: form.auto_send,
			email_to: form.email_to,
			notes: form.notes,
			lines: toLinePayload(lines),
			loaded_next_run_date: loadedNextRun
		};
		try {
			await api(templateId ? `/recurring/${templateId}` : '/recurring', {
				method: templateId ? 'PUT' : 'POST',
				body
			});
			goto(resolve('/recurring'));
		} catch (err) {
			error = err instanceof Error ? err.message : 'Klaida';
			saving = false;
		}
	}
</script>

<div class="mb-6 flex flex-wrap items-center gap-3">
	<Button variant="ghost" href={resolve('/recurring')}>← Atgal</Button>
	<h1 class="text-2xl font-semibold">
		{templateId ? 'Pasikartojantis šablonas' : 'Naujas pasikartojantis šablonas'}
	</h1>
	{#if sourceNumber}
		<span class="text-sm text-muted-foreground">pagal sąskaitą {sourceNumber}</span>
	{/if}
</div>

{#if loaded}
	<form onsubmit={save}>
		<Card.Root class="mx-auto max-w-3xl">
			<Card.Content class="space-y-5 pt-6">
				<div class="grid grid-cols-1 gap-4 sm:grid-cols-2">
					<div class="space-y-1.5">
						<Label>Klientas *</Label>
						<Select.Root type="single" bind:value={form.client_id}>
							<Select.Trigger class="w-full">{client?.name ?? 'Pasirinkite'}</Select.Trigger>
							<Select.Content>
								{#each clients as c (c.id)}
									<Select.Item value={String(c.id)} label={c.name}>{c.name}</Select.Item>
								{/each}
								{#if clients.length === 0}
									<div class="px-3 py-2 text-sm text-muted-foreground">
										Klientų nėra – sukurkite skiltyje „Klientai“
									</div>
								{/if}
							</Select.Content>
						</Select.Root>
					</div>
					<div class="grid grid-cols-1 gap-2 sm:grid-cols-2">
						<div class="space-y-1.5">
							<Label>Serija</Label>
							<Select.Root type="single" bind:value={form.series}>
								<Select.Trigger class="w-full">{form.series || 'Numatytoji'}</Select.Trigger>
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
							<Label>Dažnumas</Label>
							<Select.Root type="single" bind:value={form.frequency}>
								<Select.Trigger class="w-full">{FREQ_LABELS[form.frequency]}</Select.Trigger>
								<Select.Content>
									{#each Object.entries(FREQ_LABELS) as [v, l] (v)}
										<Select.Item value={v} label={l}>{l}</Select.Item>
									{/each}
								</Select.Content>
							</Select.Root>
						</div>
					</div>
				</div>

				<div class="grid grid-cols-1 gap-4 sm:grid-cols-3">
					<div class="space-y-1.5">
						<Label>Kita sąskaita *</Label>
						<Input type="date" bind:value={form.next_run_date} required />
					</div>
					<div class="space-y-1.5">
						<Label>Kartoti iki</Label>
						<Input
							type="date"
							bind:value={form.end_date}
							min={form.active ? form.next_run_date : undefined}
						/>
					</div>
					<div class="space-y-1.5">
						<Label>Apmokėti per (d.)</Label>
						<Input type="number" min="0" max="365" step="1" bind:value={form.due_days} />
					</div>
				</div>

				<div>
					<Label class="mb-2 block">Eilutės *</Label>
					<LineEditor bind:lines bind:services />
				</div>

				<div class="space-y-1.5">
					<Label>Pastabos sąskaitoje</Label>
					<Textarea bind:value={form.notes} rows={2} />
				</div>

				<div class="space-y-3 rounded-md border p-3">
					<label class="flex items-center gap-2 text-sm">
						<input type="checkbox" bind:checked={form.auto_send} /> Siųsti automatiškai el. paštu
					</label>
					{#if form.auto_send}
						<div class="space-y-1.5">
							<Label>Gavėjo el. paštas</Label>
							<Input
								type="email"
								bind:value={form.email_to}
								placeholder={client?.email || 'kliento el. paštas'}
							/>
							{#if !form.email_to && client && !client.email}
								<p class="text-xs text-destructive">
									Klientas neturi el. pašto – įveskite gavėją, kitaip sąskaita nebus išsiųsta.
								</p>
							{/if}
						</div>
					{/if}
					{#if templateId}
						<label class="flex items-center gap-2 text-sm">
							<input type="checkbox" bind:checked={form.active} /> Aktyvus
						</label>
					{/if}
				</div>

				<div class="flex flex-wrap items-center justify-between gap-3 border-t pt-4">
					<p class="text-sm text-muted-foreground">
						Kita sąskaita {fmtDate(form.next_run_date)}, toliau {FREQ_LABELS[
							form.frequency
						].toLowerCase()}{form.end_date ? ` iki ${fmtDate(form.end_date)}` : ''}.
					</p>
					<span class="text-lg font-semibold">Iš viso: {fmtEur(total)}</span>
					<Button type="submit" disabled={saving || !form.client_id}>
						{saving ? 'Saugoma…' : templateId ? 'Išsaugoti' : 'Sukurti šabloną'}
					</Button>
				</div>
				{#if error}<p class="text-sm text-destructive">{error}</p>{/if}
			</Card.Content>
		</Card.Root>
	</form>
{:else if error}
	<p class="text-sm text-destructive">{error}</p>
{/if}
