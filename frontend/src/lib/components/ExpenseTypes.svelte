<script lang="ts">
	import { onMount } from 'svelte';
	import { api } from '#lib/api';
	import type { Category } from '#lib/types';
	import { ArrowDown, ArrowUp, Trash2 } from '@lucide/svelte';
	import { Button } from '#lib/components/ui/button';
	import { Input } from '#lib/components/ui/input';
	import { Label } from '#lib/components/ui/label';
	import * as Card from '#lib/components/ui/card';

	let types = $state<Category[]>([]);
	let newName = $state('');
	let msg = $state('');

	async function load() {
		types = await api<Category[]>('/ledger/categories?kind=expense');
	}

	onMount(load);

	async function run(fn: () => Promise<unknown>) {
		msg = '';
		try {
			await fn();
		} catch (err) {
			msg = err instanceof Error ? err.message : 'Klaida';
		}
		await load();
	}

	const save = (t: Category, patch: Partial<Category> = {}) =>
		api(`/ledger/categories/${t.id}`, {
			method: 'PUT',
			body: { kind: 'expense', name: t.name, is_deductible: t.is_deductible, ...patch }
		});

	function rename(t: Category, name: string) {
		name = name.trim();
		if (!name || name === t.name) return;
		run(() => save(t, { name }));
	}

	function move(i: number, dir: -1 | 1) {
		const order = [...types];
		[order[i], order[i + dir]] = [order[i + dir], order[i]];
		run(() =>
			Promise.all(
				order
					.map((t, idx) => [t, idx + 1] as const)
					.filter(([t, pos]) => t.position !== pos)
					.map(([t, position]) => save(t, { position }))
			)
		);
	}

	function remove(t: Category) {
		if (!confirm(`Ištrinti „${t.name}“? Įrašams ir pirkimams rūšis bus išvalyta.`)) return;
		run(() => api(`/ledger/categories/${t.id}`, { method: 'DELETE' }));
	}

	function add(e: SubmitEvent) {
		e.preventDefault();
		run(async () => {
			await api('/ledger/categories', { method: 'POST', body: { kind: 'expense', name: newName } });
			newName = '';
		});
	}
</script>

<Card.Root>
	<Card.Header>
		<Card.Title>Išlaidų rūšys</Card.Title>
		<Card.Description>
			Taikant faktines išlaidas, kiekviena rūšis yra atskiras žurnalo išlaidų stulpelis. Pradinis
			sąrašas sudarytas pagal VMI tipinių išlaidų sąrašą. PSD ir VSD įmokoms rūšis priskiriama
			automatiškai.
		</Card.Description>
	</Card.Header>
	<Card.Content class="space-y-2">
		{#each types as t, i (t.id)}
			<div class="flex items-center gap-2 border-b pb-2 last:border-0">
				<Input
					class="h-8 min-w-0 flex-1"
					value={t.name}
					maxlength={100}
					aria-label="Pavadinimas"
					onchange={(e) => rename(t, e.currentTarget.value)}
				/>
				{#if t.tax_kind}
					<span class="text-xs text-muted-foreground uppercase">{t.tax_kind}</span>
				{/if}
				<label class="flex shrink-0 items-center gap-1 text-xs" title="Leidžiami atskaitymai">
					<input
						type="checkbox"
						checked={t.is_deductible}
						onchange={(e) => run(() => save(t, { is_deductible: e.currentTarget.checked }))}
					/>
					atsk.
				</label>
				<Button
					variant="ghost"
					size="icon"
					class="h-7 w-7"
					aria-label="Aukštyn"
					disabled={i === 0}
					onclick={() => move(i, -1)}><ArrowUp class="size-3.5" /></Button
				>
				<Button
					variant="ghost"
					size="icon"
					class="h-7 w-7"
					aria-label="Žemyn"
					disabled={i === types.length - 1}
					onclick={() => move(i, 1)}><ArrowDown class="size-3.5" /></Button
				>
				<Button
					variant="ghost"
					size="icon"
					class="h-7 w-7 text-destructive"
					aria-label="Ištrinti"
					onclick={() => remove(t)}><Trash2 class="size-3.5" /></Button
				>
			</div>
		{/each}
		<form onsubmit={add} class="flex items-end gap-2 pt-1">
			<div class="min-w-0 flex-1 space-y-1.5">
				<Label>Nauja išlaidų rūšis</Label>
				<Input bind:value={newName} maxlength={100} required />
			</div>
			<Button type="submit" variant="outline">Pridėti</Button>
		</form>
		{#if msg}<p class="text-sm text-destructive">{msg}</p>{/if}
	</Card.Content>
</Card.Root>
