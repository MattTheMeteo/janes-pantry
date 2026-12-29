<script lang="ts">
	import '../app.css';
	import favicon from '#lib/assets/favicon.svg';
	import FlowerMark from '#lib/components/FlowerMark.svelte';
	import { getClerk } from '#lib/clerk';
	import { page } from '$app/state';
	import type { LayoutProps } from './$types';

	let { children, data }: LayoutProps = $props();
	let path = $derived(page.url.pathname);
	let userButtonError = $state(false);

	let recipesActive = $derived(path === '/' || path.startsWith('/recipes/'));
	let uploadActive = $derived(path.startsWith('/upload'));
	let activityActive = $derived(path.startsWith('/activity'));
	let manageActive = $derived(path.startsWith('/manage'));
	let signInHref = $derived(
		path === '/login'
			? '/login'
			: `/login?next=${encodeURIComponent(page.url.pathname + page.url.search)}`
	);

	function mountUserButton(node: HTMLDivElement) {
		if (!data.clerkPublishableKey) return;
		let active = true;
		let mountedClerk: Awaited<ReturnType<typeof getClerk>> | null = null;

		void getClerk(data.clerkPublishableKey)
			.then((clerk) => {
				if (!active) return;
				clerk.mountUserButton(node);
				mountedClerk = clerk;
			})
			.catch(() => {
				if (!active) return;
				userButtonError = true;
			});

		return () => {
			active = false;
			if (mountedClerk) {
				mountedClerk.unmountUserButton(node);
			}
		};
	}
</script>

<svelte:head>
	<link rel="icon" href={favicon} />
	<title>Jane's Pantry</title>
	<meta name="description" content="A family recipe box." />
</svelte:head>

<div class="site-frame">
	<a class="skip-link" href="#main-content">Skip to content</a>
	<header class="site-header">
		<div class="shell site-header-inner">
			<a class="brand" href="/">
				<FlowerMark size={34} />
				<span>Jane's Pantry</span>
			</a>
			<nav class="site-nav" aria-label="Main navigation">
				<a
					href="/"
					class={{ active: recipesActive }}
					aria-current={recipesActive ? 'page' : undefined}
				>
					Recipes
				</a>
				{#if data.user}
					<a
						href="/upload"
						class={{ active: uploadActive }}
						aria-current={uploadActive ? 'page' : undefined}
					>
						Upload
					</a>
					<a
						href="/activity"
						class={{ active: activityActive }}
						aria-current={activityActive ? 'page' : undefined}
					>
						Activity
					</a>
					{#if data.user.isAdmin}
						<a
							href="/manage"
							class={{ active: manageActive }}
							aria-current={manageActive ? 'page' : undefined}
						>
							Manage
						</a>
					{/if}
					{#if data.clerkPublishableKey}
						<div class="clerk-user-slot" {@attach mountUserButton}></div>
					{/if}
					{#if userButtonError}
						<span class="user-fallback" title={data.user.email || data.user.name}>
							{data.user.name || data.user.email || 'Signed in'}
						</span>
					{/if}
				{:else}
					<a href={signInHref} aria-current={path === '/login' ? 'page' : undefined}>
						Family sign in
					</a>
				{/if}
			</nav>
		</div>
	</header>

	<main id="main-content" class="page" tabindex="-1">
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

<style>
	.skip-link {
		position: absolute;
		left: 12px;
		top: -100px;
		z-index: 100;
		padding: 10px 14px;
		background: var(--card);
		color: var(--ink);
		border: 2px solid var(--violet);
		border-radius: 4px;
		text-decoration: none;
	}

	.skip-link:focus {
		top: 12px;
	}

	.clerk-user-slot {
		display: inline-flex;
		align-items: center;
		min-width: 32px;
		min-height: 32px;
	}

	.user-fallback {
		color: var(--muted);
		font-size: 13px;
		max-width: 180px;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}
</style>
