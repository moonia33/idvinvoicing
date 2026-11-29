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
	let error = $state('');
	async function load() {
		templates = await api<RecurringTemplate[]>('/recurring');
	}

	onMount(load);

	async function toggle(t: RecurringTemplate) {
		error = '';
		try {
			await api(`/recurring/${t.id}/active`, { method: 'POST', body: { active: !t.active } });
		} catch (e) {
			error = e instanceof Error ? e.message : 'Nepavyko pakeisti būsenos';
		}
		await load();
	}

	async function remove(t: RecurringTemplate) {
		if (!confirm('Ištrinti šabloną?')) return;
		await api(`/recurring/${t.id}`, { method: 'DELETE' });
		await load();
	}
</script>

<div class="mb-6 flex flex-wrap items-center justify-between gap-3">
	<h1 class="text-2xl font-semibold">Pasikartojančios sąskaitos</h1>
	<Button href={resolve('/recurring/new')}>Naujas šablonas</Button>
</div>

{#if error}<p class="mb-4 text-sm text-destructive">{error}</p>{/if}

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
