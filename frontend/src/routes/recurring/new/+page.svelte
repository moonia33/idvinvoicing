<script lang="ts">
	import { page } from '$app/state';
	import RecurringForm from '#lib/components/RecurringForm.svelte';

	const from = Number(page.url.searchParams.get('from')) || null;
</script>

<RecurringForm fromInvoiceId={from} />
