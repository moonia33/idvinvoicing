<script lang="ts">
	import { api } from '#lib/api';
	import type { Service } from '#lib/types';
	import { fmtEur, UNITS } from '#lib/format';
	import { emptyLine, type EditorLine } from '#lib/recurring';
	import { Button } from '#lib/components/ui/button';
	import { Input } from '#lib/components/ui/input';
	import { Label } from '#lib/components/ui/label';
	import * as Select from '#lib/components/ui/select';
	import * as Dialog from '#lib/components/ui/dialog';
	import { Plus, Trash2 } from '@lucide/svelte';

	let {
		lines = $bindable(),
		services = $bindable()
	}: { lines: EditorLine[]; services: Service[] } = $props();

	let serviceDialog = $state(false);
	let dialogError = $state('');
	let serviceForm = $state({ name: '', code: '', unit: 'vnt.', unit_price: '' });
	let serviceLineIdx = $state(0);

	function addLine() {
		lines = [...lines, emptyLine()];
	}

	function removeLine(i: number) {
		lines = lines.filter((_, idx) => idx !== i);
	}

	function pickService(i: number, serviceId: string | undefined) {
		const s = services.find((x) => String(x.id) === serviceId);
		if (!s) return;
		lines[i].description = s.name;
		lines[i].unit = s.unit;
		lines[i].unit_price = s.unit_price;
		lines[i].service_id = serviceId ?? '';
	}

	function openServiceDialog(i: number) {
		serviceLineIdx = i;
		serviceForm = { name: '', code: '', unit: 'vnt.', unit_price: '' };
		dialogError = '';
		serviceDialog = true;
	}

	async function createService(e: SubmitEvent) {
		e.preventDefault();
		e.stopPropagation();
		dialogError = '';
		try {
			const s = await api<Service>('/services', { method: 'POST', body: serviceForm });
			services = [...services, s];
			pickService(serviceLineIdx, String(s.id));
			serviceDialog = false;
		} catch (err) {
			dialogError = err instanceof Error ? err.message : 'Klaida';
		}
	}
</script>

<div class="space-y-2">
	{#each lines as line, i (i)}
		<div class="flex flex-wrap items-center gap-2 border-b pb-2 sm:flex-nowrap sm:border-0 sm:pb-0">
			<div class="flex w-full gap-2 sm:w-auto">
				<Select.Root type="single" value={line.service_id} onValueChange={(v) => pickService(i, v)}>
					<Select.Trigger class="w-full sm:w-48">
						{services.find((s) => String(s.id) === line.service_id)?.name ?? 'Iš katalogo…'}
					</Select.Trigger>
					<Select.Content>
						{#each services as s (s.id)}
							<Select.Item value={String(s.id)} label={s.name}>
								{s.code ? `${s.code} ` : ''}{s.name} – {fmtEur(s.unit_price)}
							</Select.Item>
						{/each}
						{#if services.length === 0}
							<div class="px-3 py-2 text-sm text-muted-foreground">
								Katalogas tuščias – sukurkite „+“
							</div>
						{/if}
					</Select.Content>
				</Select.Root>
				<Button
					variant="outline"
					size="icon"
					type="button"
					onclick={() => openServiceDialog(i)}
					title="Nauja paslauga"
				>
					<Plus class="size-4" />
				</Button>
			</div>
			<Input
				class="min-w-40 flex-1"
				placeholder="Aprašymas"
				bind:value={line.description}
				required
			/>
			<Input
				class="w-20"
				type="number"
				step="0.001"
				min="0.001"
				bind:value={line.quantity}
				title="Kiekis"
			/>
			<Select.Root type="single" bind:value={line.unit}>
				<Select.Trigger class="w-20">{line.unit}</Select.Trigger>
				<Select.Content>
					{#each UNITS as u (u)}
						<Select.Item value={u} label={u}>{u}</Select.Item>
					{/each}
				</Select.Content>
			</Select.Root>
			<Input
				class="w-28"
				type="number"
				step="0.01"
				min="0"
				placeholder="Kaina EUR"
				bind:value={line.unit_price}
				required
			/>
			<Button
				variant="ghost"
				size="icon"
				type="button"
				onclick={() => removeLine(i)}
				disabled={lines.length === 1}
				title="Pašalinti eilutę"
			>
				<Trash2 class="size-4" />
			</Button>
		</div>
	{/each}
</div>
<Button variant="outline" size="sm" type="button" class="mt-2" onclick={addLine}>
	<Plus class="size-4" /> Pridėti eilutę
</Button>

<Dialog.Root bind:open={serviceDialog}>
	<Dialog.Content>
		<Dialog.Header><Dialog.Title>Nauja prekė/paslauga</Dialog.Title></Dialog.Header>
		<form onsubmit={createService} class="space-y-3">
			<div class="grid grid-cols-1 gap-3 sm:grid-cols-3">
				<div class="col-span-2 space-y-1.5">
					<Label>Pavadinimas *</Label><Input bind:value={serviceForm.name} required />
				</div>
				<div class="space-y-1.5"><Label>Kodas</Label><Input bind:value={serviceForm.code} /></div>
			</div>
			<div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
				<div class="space-y-1.5">
					<Label>Vienetas</Label>
					<Select.Root type="single" bind:value={serviceForm.unit}>
						<Select.Trigger>{serviceForm.unit}</Select.Trigger>
						<Select.Content>
							{#each UNITS as u (u)}<Select.Item value={u} label={u}>{u}</Select.Item>{/each}
						</Select.Content>
					</Select.Root>
				</div>
				<div class="space-y-1.5">
					<Label>Kaina EUR *</Label><Input
						type="number"
						step="0.01"
						min="0"
						bind:value={serviceForm.unit_price}
						required
					/>
				</div>
			</div>
			{#if dialogError}<p class="text-sm text-destructive">{dialogError}</p>{/if}
			<Dialog.Footer><Button type="submit">Sukurti</Button></Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>
