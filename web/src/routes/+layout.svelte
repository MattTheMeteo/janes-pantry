<script lang="ts">
	import '../app.css';
	import favicon from '#lib/assets/favicon.svg';
	import { page } from '$app/state';
	import type { LayoutProps } from './$types';

	let { children }: LayoutProps = $props();
	let path = $derived(page.url.pathname);
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
	<title>Jane's Pantry</title>
	<meta name="description" content="A private, local-first family recipe box." />
</svelte:head>

<header class="site-header">
	<div class="shell site-header-inner">
		<a class="brand" href="/">
			<span class="brand-mark">JP</span>
			<span>Jane's Pantry</span>
		</a>
		<nav class="site-nav" aria-label="Main navigation">
			<a href="/" class={{ active: path === '/' || path.startsWith('/recipes/') }}>Recipes</a>
			<a href="/upload" class={{ active: path.startsWith('/upload') }}>Upload</a>
			<a href="/activity" class={{ active: path.startsWith('/activity') }}>Activity</a>
		</nav>
		<span class="local-pill">Family recipe box</span>
	</div>
</header>

<main class="page">
	{@render children()}
</main>

<footer class="site-footer">
	<div class="shell site-footer-inner">
		<span>Jane's Pantry · a little bit of butter, a little bit of OCR.</span>
		<span>Private family site · processed by our home GPU</span>
	</div>
</footer>
