<script lang="ts">
	import '../app.css';
	import favicon from '#lib/assets/favicon.svg';
	import FlowerMark from '#lib/components/FlowerMark.svelte';
	import { page } from '$app/state';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();
	let path = $derived(page.url.pathname);
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
	<title>Jane's Pantry</title>
	<meta name="description" content="A private family recipe box, read by our local AI model." />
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
				<a href="/upload" class={{ active: path.startsWith('/upload') }}>Upload</a>
				<a href="/activity" class={{ active: path.startsWith('/activity') }}>Activity</a>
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
			<span class="footer-note">
				A family recipe box. Photos are stored privately and read by our local AI model, never
				sent to a hosted OCR service.
			</span>
		</div>
	</footer>
</div>
