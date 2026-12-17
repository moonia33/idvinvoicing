<script lang="ts">
	import { onMount } from 'svelte';
	import { api } from '#lib/api';
	import type { Category, Contact } from '#lib/types';
	import { Button } from '#lib/components/ui/button';
	import { Input } from '#lib/components/ui/input';
	import { Label } from '#lib/components/ui/label';
	import * as Card from '#lib/components/ui/card';
	import * as Table from '#lib/components/ui/table';
	import * as Dialog from '#lib/components/ui/dialog';
	import * as Select from '#lib/components/ui/select';
	import { Textarea } from '#lib/components/ui/textarea';
	import { Trash2 } from '@lucide/svelte';

	let suppliers = $state<Contact[]>([]);
	let open = $state(false);
	let editing = $state<Contact | null>(null);
	let form = $state({
		name: '',
		code: '',
		vat_code: '',
		email: '',
		address: '',
		is_client: false,
		is_supplier: true,
		default_category_id: ''
	});
	let types = $state<Category[]>([]);
	const typeName = (id: string | number | null) =>
		types.find((t) => String(t.id) === String(id ?? ''))?.name ?? '— nenurodyta —';
	let error = $state('');

	async function load() {
		[suppliers, types] = await Promise.all([
			api<Contact[]>('/suppliers'),
			api<Category[]>('/ledger/categories?kind=expense')
		]);
	}

	onMount(load);

	function openCreate() {
		editing = null;
		form = {
			name: '',
			code: '',
			vat_code: '',
			email: '',
			address: '',
			is_client: false,
			is_supplier: true,
			default_category_id: ''
		};
		open = true;
	}

	function openEdit(s: Contact) {
		editing = s;
		form = {
			name: s.name,
			code: s.code,
			vat_code: s.vat_code,
			email: s.email,
			address: s.address,
			is_client: s.is_client,
			is_supplier: s.is_supplier,
			default_category_id: s.default_category_id ? String(s.default_category_id) : ''
		};
		open = true;
	}

	async function save(e: SubmitEvent) {
		e.preventDefault();
		error = '';
		if (!form.is_client && !form.is_supplier) {
			error = 'Pažymėkite bent vieną rolę (klientas arba tiekėjas)';
			return;
		}
		const body = {
			...form,
			default_category_id: form.default_category_id ? Number(form.default_category_id) : null
		};
		try {
			if (editing) {
				await api(`/suppliers/${editing.id}`, { method: 'PUT', body });
			} else {
				await api('/suppliers', { method: 'POST', body });
			}
			open = false;
			await load();
		} catch (err) {
			error = err instanceof Error ? err.message : 'Klaida';
		}
	}

	async function remove(s: Contact) {
		if (!confirm(`Ištrinti tiekėją „${s.name}“?`)) return;
		await api(`/suppliers/${s.id}`, { method: 'DELETE' });
		await load();
	}
</script>

<div class="mb-6 flex flex-wrap items-center justify-between gap-3">
	<h1 class="text-2xl font-semibold">Tiekėjai</h1>
	<Button onclick={openCreate}>Naujas tiekėjas</Button>
</div>

<Card.Root>
	<Table.Root>
		<Table.Header>
			<Table.Row>
				<Table.Head>Pavadinimas</Table.Head>
				<Table.Head>Kodas</Table.Head>
				<Table.Head>PVM kodas</Table.Head>
				<Table.Head>El. paštas</Table.Head>
				<Table.Head>Išlaidų rūšis</Table.Head>
				<Table.Head class="w-16"></Table.Head>
			</Table.Row>
		</Table.Header>
		<Table.Body>
			{#each suppliers as s (s.id)}
				<Table.Row class="cursor-pointer" onclick={() => openEdit(s)}>
					<Table.Cell class="font-medium">{s.name}</Table.Cell>
					<Table.Cell>{s.code}</Table.Cell>
					<Table.Cell>{s.vat_code}</Table.Cell>
					<Table.Cell>{s.email}</Table.Cell>
					<Table.Cell class="max-w-[14rem] truncate" title={typeName(s.default_category_id)}
						>{s.default_category_id ? typeName(s.default_category_id) : ''}</Table.Cell
					>
					<Table.Cell>
						<Button
							variant="ghost"
							size="icon"
							onclick={(e: MouseEvent) => {
								e.stopPropagation();
								remove(s);
							}}
						>
							<Trash2 class="size-4" />
						</Button>
					</Table.Cell>
				</Table.Row>
			{/each}
			{#if suppliers.length === 0}
				<Table.Row
					><Table.Cell colspan={6} class="text-center text-muted-foreground"
						>Tiekėjų nėra</Table.Cell
					></Table.Row
				>
			{/if}
		</Table.Body>
	</Table.Root>
</Card.Root>

<Dialog.Root bind:open>
	<Dialog.Content>
		<Dialog.Header>
			<Dialog.Title>{editing ? 'Redaguoti tiekėją' : 'Naujas tiekėjas'}</Dialog.Title>
		</Dialog.Header>
		<form onsubmit={save} class="min-w-0 space-y-3">
			<div class="space-y-1.5">
				<Label>Pavadinimas *</Label><Input bind:value={form.name} required />
			</div>
			<div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
				<div class="space-y-1.5"><Label>Įm. kodas</Label><Input bind:value={form.code} /></div>
				<div class="space-y-1.5"><Label>PVM kodas</Label><Input bind:value={form.vat_code} /></div>
			</div>
			<div class="space-y-1.5">
				<Label>El. paštas</Label><Input type="email" bind:value={form.email} />
			</div>
			<div class="space-y-1.5">
				<Label>Adresas</Label><Textarea bind:value={form.address} rows={2} />
			</div>
			<div class="space-y-1.5">
				<Label>Numatytoji išlaidų rūšis</Label>
				<Select.Root type="single" bind:value={form.default_category_id}>
					<Select.Trigger class="w-full min-w-0"
						><span class="truncate">{typeName(form.default_category_id)}</span></Select.Trigger
					>
					<Select.Content>
						<Select.Item value="" label="— nenurodyta —">— nenurodyta —</Select.Item>
						{#each types as t (t.id)}
							<Select.Item value={String(t.id)} label={t.name}>{t.name}</Select.Item>
						{/each}
					</Select.Content>
				</Select.Root>
			</div>
			<div class="flex gap-4 text-sm">
				<label class="flex items-center gap-2">
					<input type="checkbox" bind:checked={form.is_client} /> Klientas
				</label>
				<label class="flex items-center gap-2">
					<input type="checkbox" bind:checked={form.is_supplier} /> Tiekėjas
				</label>
			</div>
			{#if error}<p class="text-sm text-destructive">{error}</p>{/if}
			<Dialog.Footer>
				<Button type="submit">{editing ? 'Išsaugoti' : 'Sukurti'}</Button>
			</Dialog.Footer>
		</form>
	</Dialog.Content>
</Dialog.Root>
