<script lang="ts">
	import '../app.css';
	import favicon from '#lib/assets/favicon.svg';
	import FlowerMark from '#lib/components/FlowerMark.svelte';
	import { page } from '$app/state';
	import type { LayoutProps } from './$types';

	let { children, data }: LayoutProps = $props();
	let path = $derived(page.url.pathname);
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
	<title>Jane's Pantry</title>
	<meta name="description" content="A family recipe box." />
</svelte:head>

<div class="site-frame">
	<header class="site-header">
		<div class="shell site-header-inner">
			<a class="brand" href="/">
				<FlowerMark size={34} />
				<span>Jane's Pantry</span>
			</a>
			<nav class="site-nav" aria-label="Main navigation">
				<a href="/" class={{ active: path === '/' || path.startsWith('/recipes/') }}>Recipes</a>
				{#if data.user}
					<a href="/upload" class={{ active: path.startsWith('/upload') }}>Upload</a>
					<a href="/activity" class={{ active: path.startsWith('/activity') }}>Activity</a>
					<a href="/logout" data-sveltekit-reload>Sign out</a>
				{:else}
					<a href={`/login?next=${encodeURIComponent(path)}`} data-sveltekit-reload>
						Family sign in
					</a>
				{/if}
			</nav>
		</div>
	</header>

	<main class="page">
		<div class="shell">
			{@render children()}
		</div>
	</main>

	<footer class="site-footer">
		<div class="shell site-footer-inner">
			<span class="footer-brand">
				<FlowerMark size={24} />
				Jane's Pantry
			</span>
			<span class="footer-note">Jane Moore's Recipe Box</span>
		</div>
	</footer>
</div>
