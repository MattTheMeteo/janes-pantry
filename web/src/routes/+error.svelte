<script lang="ts">
	import FlowerMark from '#lib/components/FlowerMark.svelte';
	import { page } from '$app/state';

	let isNotFound = $derived(page.status === 404);
	let heading = $derived(isNotFound ? 'Recipe not found' : 'Something went wrong');
	let message = $derived(
		page.error?.message ||
			(isNotFound
				? "We couldn't find that page in the recipe box."
				: 'An unexpected error occurred while loading this page.')
	);
</script>

<svelte:head>
	<title>{heading} · Jane's Pantry</title>
</svelte:head>

<section class="error-shell">
	<FlowerMark size={40} />
	<p class="error-code">{page.status}</p>
	<h1>{heading}</h1>
	<p class="error-copy">{message}</p>
	<a class="btn" href="/">Back to the recipe box</a>
</section>

<style>
	.error-shell {
		max-width: 520px;
		margin: 48px auto;
		padding: 36px 32px;
		text-align: center;
		display: grid;
		justify-items: center;
		gap: 12px;
		background: var(--card);
		border: 1px solid var(--line-strong);
		border-top: 4px solid var(--violet);
		border-radius: 3px;
		box-shadow: 6px 6px 0 var(--lilac);
	}

	.error-code {
		margin: 4px 0 0;
		font-size: 12px;
		font-weight: 700;
		letter-spacing: 0.08em;
		color: var(--muted);
	}

	h1 {
		margin: 0;
		font-family: var(--display);
		font-size: clamp(32px, 4.5vw, 44px);
		font-weight: 500;
		letter-spacing: -0.025em;
		line-height: 1.05;
	}

	.error-copy {
		margin: 0 0 10px;
		color: var(--muted);
		font-size: 15px;
		line-height: 1.6;
	}
</style>
