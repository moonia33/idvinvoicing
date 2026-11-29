<script lang="ts">
	import './layout.css';
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { resolve } from '$app/paths';
	import { page } from '$app/state';
	import { MediaQuery } from 'svelte/reactivity';
	import favicon from '#lib/assets/favicon.svg';
	import { auth } from '#lib/auth.svelte';
	import { cn } from '#lib/utils.js';
	import { Button } from '#lib/components/ui/button';
	import * as Select from '#lib/components/ui/select';
	import {
		LayoutDashboard,
		FileText,
		Users,
		BookOpen,
		Repeat,
		Calculator,
		Settings,
		LogOut,
		Package,
		ShoppingCart,
		Truck,
		Plus,
		Wallet,
		Menu,
		X
	} from '@lucide/svelte';
	import type { LayoutProps } from './$types';
	import { api } from '#lib/api';
	import type { Profile } from '#lib/types';

	let { children }: LayoutProps = $props();

	let tenantLogo = $state('');
	$effect(() => {
		const tenantId = auth.currentTenant?.id;
		tenantLogo = '';
		if (!tenantId) return;
		api<Profile>('/profile')
			.then((p) => (tenantLogo = p.logo ?? ''))
			.catch(() => {});
	});

	const NAV = [
		{ href: '/', label: 'Suvestinė', icon: LayoutDashboard },
		{ href: '/invoices', label: 'Sąskaitos', icon: FileText },
		{ href: '/services', label: 'Paslaugos', icon: Package },
		{ href: '/clients', label: 'Klientai', icon: Users },
		{ href: '/purchases', label: 'Pirkimai', icon: ShoppingCart },
		{ href: '/suppliers', label: 'Tiekėjai', icon: Truck },
		{ href: '/payments', label: 'Mokėjimai', icon: Wallet },
		{ href: '/journal', label: 'Žurnalas', icon: BookOpen },
		{ href: '/recurring', label: 'Pasikartojančios', icon: Repeat },
		{ href: '/taxes', label: 'Mokesčiai', icon: Calculator },
		{ href: '/settings', label: 'Nustatymai', icon: Settings }
	];

	const PUBLIC_PATHS = ['/login', '/select-tenant'];

	let navOpen = $state(false);
	const mobile = new MediaQuery('max-width: 767.98px');
	$effect(() => {
		void page.url.pathname;
		navOpen = false;
	});

	onMount(() => {
		auth.load();
	});

	$effect(() => {
		if (!auth.loaded) return;
		const path = page.url.pathname;
		if (!auth.user && path !== '/login') {
			goto(resolve('/login'));
		} else if (auth.user && !auth.user.current_tenant_id && path !== '/select-tenant') {
			goto(resolve('/select-tenant'));
		}
	});

	async function onTenantChange(v: string | undefined) {
		if (v) await auth.switchTenant(Number(v));
	}
</script>

<svelte:window onkeydown={(e) => e.key === 'Escape' && (navOpen = false)} />

<svelte:head>
	<link rel="icon" href={favicon} />
	<title>IDV Apskaita</title>
</svelte:head>

{#if !auth.loaded}
	<div class="flex h-screen items-center justify-center text-muted-foreground">Kraunama…</div>
{:else if !auth.user || (!auth.currentTenant && page.url.pathname !== '/select-tenant') || PUBLIC_PATHS.includes(page.url.pathname)}
	{@render children()}
{:else}
	<div class="flex min-h-screen">
		<header
			inert={navOpen}
			class="fixed inset-x-0 top-0 z-30 flex h-14 items-center gap-2 border-b bg-background px-3 md:hidden"
		>
			<Button
				variant="ghost"
				size="icon"
				aria-label="Meniu"
				aria-expanded={navOpen}
				aria-controls="app-nav"
				onclick={() => (navOpen = true)}
			>
				<Menu class="size-5" />
			</Button>
			{#if tenantLogo}
				<img src={tenantLogo} alt="" class="h-7 max-w-12 object-contain" />
			{/if}
			<span class="truncate font-semibold">{auth.currentTenant?.name ?? 'IDV Apskaita'}</span>
		</header>
		{#if navOpen}
			<button
				type="button"
				class="fixed inset-0 z-40 bg-black/40 md:hidden"
				aria-label="Uždaryti meniu"
				onclick={() => (navOpen = false)}
			></button>
		{/if}
		<aside
			id="app-nav"
			inert={mobile.current && !navOpen}
			class={cn(
				'fixed inset-y-0 left-0 z-50 flex w-64 flex-col overflow-x-hidden overflow-y-auto border-r bg-background transition-transform duration-200 md:sticky md:top-0 md:h-screen md:w-60 md:translate-x-0 md:bg-muted/30',
				navOpen ? 'translate-x-0' : '-translate-x-full'
			)}
		>
			<div class="flex items-center gap-2 px-4 py-4">
				{#if tenantLogo}
					<img src={tenantLogo} alt="" class="h-8 max-w-12 object-contain" />
				{/if}
				<span class="text-lg font-semibold">IDV Apskaita</span>
				<Button
					variant="ghost"
					size="icon"
					class="ml-auto md:hidden"
					aria-label="Uždaryti meniu"
					onclick={() => (navOpen = false)}
				>
					<X class="size-5" />
				</Button>
			</div>
			<nav class="flex-1 space-y-0.5 px-2">
				{#each NAV as item (item.href)}
					{@const Icon = item.icon}
					<a
						href={resolve(item.href as '/')}
						class={cn(
							'flex items-center gap-2 rounded-md px-3 py-2 text-sm hover:bg-muted',
							page.url.pathname === item.href && 'bg-muted font-medium'
						)}
					>
						<Icon class="size-4" />
						{item.label}
					</a>
				{/each}
			</nav>
			<div class="space-y-2 border-t p-3">
				<Select.Root
					type="single"
					value={String(auth.currentTenant?.id ?? '')}
					onValueChange={onTenantChange}
				>
					<Select.Trigger class="w-full">{auth.currentTenant?.name}</Select.Trigger>
					<Select.Content>
						{#each auth.tenants as t (t.id)}
							<Select.Item value={String(t.id)} label={t.name}>{t.name}</Select.Item>
						{/each}
					</Select.Content>
				</Select.Root>
				<Button
					variant="ghost"
					class="w-full justify-start"
					onclick={() => goto(resolve('/select-tenant'))}
				>
					<Plus class="size-4" /> Veiklos…
				</Button>
				<Button variant="ghost" class="w-full justify-start" onclick={() => auth.logout()}>
					<LogOut class="size-4" /> Atsijungti
				</Button>
			</div>
		</aside>
		<main inert={mobile.current && navOpen} class="min-w-0 flex-1 p-4 pt-18 md:p-6">
			{@render children()}
		</main>
	</div>
{/if}
