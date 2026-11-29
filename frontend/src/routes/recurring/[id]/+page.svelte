<script lang="ts">
	import { page } from '$app/state';
	import RecurringForm from '#lib/components/RecurringForm.svelte';
</script>

{#key page.params.id}
	<RecurringForm templateId={Number(page.params.id)} />
{/key}
