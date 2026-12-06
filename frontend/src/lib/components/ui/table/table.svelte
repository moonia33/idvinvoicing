<script lang="ts">
	import { cn, type WithElementRef } from '#lib/utils.js';
	import type { HTMLTableAttributes } from 'svelte/elements';

	let {
		ref = $bindable(null),
		class: className,
		containerClass,
		children,
		...restProps
	}: WithElementRef<HTMLTableAttributes> & { containerClass?: string } = $props();
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex (slenkamas region, pasiekiamas klaviatūra) -->
<div
	data-slot="table-container"
	class={cn('relative w-full overflow-x-auto', containerClass)}
	role={containerClass ? 'region' : undefined}
	aria-label={containerClass ? 'Lentelė' : undefined}
	tabindex={containerClass ? 0 : undefined}
>
	<table
		bind:this={ref}
		data-slot="table"
		class={cn('w-full caption-bottom text-sm', className)}
		{...restProps}
	>
		{@render children?.()}
	</table>
</div>
