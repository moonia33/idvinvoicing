<script lang="ts">
	import { onMount } from 'svelte';
	import { api } from '#lib/api';
	import { resolve } from '$app/paths';
	import type { RecurringTemplate } from '#lib/types';
	import { fmtEur, fmtDate, FREQ_LABELS } from '#lib/format';
	import { Button } from '#lib/components/ui/button';
	import { Badge } from '#lib/components/ui/badge';
	import * as Card from '#lib/components/ui/card';
	import * as Table from '#lib/components/ui/table';
	import { Pencil, Trash2 } from '@lucide/svelte';

	let templates = $state<RecurringTemplate[]>([]);
	async function load() {
		templates = await api<RecurringTemplate[]>('/recurring');
	}

	onMount(load);

	async function toggle(t: RecurringTemplate) {
		await api(`/recurring/${t.id}`, {
			method: 'PUT',
			body: {
				client_id: t.client.id,
				series: t.series,
				frequency: t.frequency,
				next_run_date: t.next_run_date,
				end_date: t.end_date,
				due_days: t.due_days,
				active: !t.active,
				auto_send: t.auto_send,
				email_to: t.email_to,
				notes: t.notes,
				lines: t.lines.map((l) => ({
					description: l.description,
					quantity: l.quantity,
					unit: l.unit,
					unit_price: l.unit_price
				}))
			}
		});
		await load();
	}

	async function remove(t: RecurringTemplate) {
		if (!confirm('Ištrinti šabloną?')) return;
		await api(`/recurring/${t.id}`, { method: 'DELETE' });
		await load();
	}
</script>

<div class="mb-6 flex items-center justify-between">
	<h1 class="text-2xl font-semibold">Pasikartojančios sąskaitos</h1>
	<Button href={resolve('/recurring/new')}>Naujas šablonas</Button>
</div>

<Card.Root>
	<Table.Root>
		<Table.Header>
			<Table.Row>
				<Table.Head>Klientas</Table.Head><Table.Head>Eilutės</Table.Head>
				<Table.Head>Dažnumas</Table.Head>
				<Table.Head>Kitas vykdymas</Table.Head><Table.Head>Auto siuntimas</Table.Head>
				<Table.Head class="text-right">Suma</Table.Head><Table.Head>Būsena</Table.Head>
				<Table.Head class="w-36"></Table.Head>
			</Table.Row>
		</Table.Header>
		<Table.Body>
			{#each templates as t (t.id)}
				<Table.Row>
					<Table.Cell class="font-medium">
						<a class="hover:underline" href={resolve('/recurring/[id]', { id: String(t.id) })}
							>{t.client.name}</a
						>
					</Table.Cell>
					<Table.Cell class="max-w-64 truncate text-muted-foreground">
						{t.lines.map((l) => l.description).join(', ')}
					</Table.Cell>
					<Table.Cell>{FREQ_LABELS[t.frequency]}</Table.Cell>
					<Table.Cell>{fmtDate(t.next_run_date)}</Table.Cell>
					<Table.Cell>{t.auto_send ? 'Taip' : 'Ne'}</Table.Cell>
					<Table.Cell class="text-right">{fmtEur(t.total)}</Table.Cell>
					<Table.Cell
						><Badge variant={t.active ? 'default' : 'secondary'}
							>{t.active ? 'Aktyvus' : 'Išjungtas'}</Badge
						></Table.Cell
					>
					<Table.Cell class="flex gap-1">
						<Button
							variant="ghost"
							size="icon"
							href={resolve('/recurring/[id]', { id: String(t.id) })}
							title="Redaguoti"><Pencil class="size-4" /></Button
						>
						<Button variant="outline" size="sm" onclick={() => toggle(t)}
							>{t.active ? 'Stabdyti' : 'Įjungti'}</Button
						>
						<Button variant="ghost" size="icon" onclick={() => remove(t)}
							><Trash2 class="size-4" /></Button
						>
					</Table.Cell>
				</Table.Row>
			{/each}
			{#if templates.length === 0}
				<Table.Row
					><Table.Cell colspan={8} class="text-center text-muted-foreground"
						>Šablonų nėra. Sukurkite naują arba sąskaitos puslapyje spauskite „Sukurti
						pasikartojančią“.</Table.Cell
					></Table.Row
				>
			{/if}
		</Table.Body>
	</Table.Root>
</Card.Root>
