<script lang="ts">
	import FlowerMark from '#lib/components/FlowerMark.svelte';
	import { getClerk } from '#lib/clerk';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	let loadError = $state('');

	function mountSignIn(node: HTMLDivElement) {
		if (!data.clerkPublishableKey) return;
		let active = true;
		let mountedClerk: Awaited<ReturnType<typeof getClerk>> | null = null;

		void getClerk(data.clerkPublishableKey)
			.then((clerk) => {
				if (!active) return;
				mountedClerk = clerk;
				if (clerk.isSignedIn) {
					window.location.assign(data.next);
					return;
				}
				clerk.mountSignIn(node, {
					routing: 'hash',
					forceRedirectUrl: data.next,
					fallbackRedirectUrl: data.next
				});
			})
			.catch((err) => {
				if (!active) return;
				loadError =
					err instanceof Error ? err.message : 'Could not load the sign-in form.';
			});

		return () => {
			active = false;
			if (mountedClerk) {
				mountedClerk.unmountSignIn(node);
			}
		};
	}
</script>

<svelte:head>
	<title>Family sign in · Jane's Pantry</title>
</svelte:head>

<section class="login-shell">
	<div class="login-intro">
		<FlowerMark size={38} />
		<h1>Family sign in</h1>
		<p>Sign in with an invited family account to upload, proofread, or comment on recipes.</p>
	</div>

	{#if !data.clerkPublishableKey}
		<div class="notice" role="alert">
			Clerk is not configured yet. Add <code>CLERK_PUBLISHABLE_KEY</code> and
			<code>CLERK_SECRET_KEY</code> to your environment.
		</div>
	{:else if loadError}
		<div class="notice" role="alert">{loadError}</div>
	{:else}
		<div class="clerk-mount" {@attach mountSignIn}></div>
	{/if}
</section>

<style>
	.login-shell {
		max-width: 460px;
		margin: 34px auto 48px;
		display: grid;
		justify-items: center;
		gap: 20px;
	}

	.login-intro {
		text-align: center;
		display: grid;
		justify-items: center;
		gap: 10px;
	}

	.login-intro h1 {
		margin: 4px 0 0;
		font-family: var(--display);
		font-size: clamp(34px, 4.5vw, 44px);
		font-weight: 500;
		letter-spacing: -0.025em;
		line-height: 1.05;
	}

	.login-intro p {
		margin: 0;
		color: var(--muted);
		font-size: 14px;
		line-height: 1.6;
		max-width: 38ch;
	}

	.clerk-mount {
		width: 100%;
		display: flex;
		justify-content: center;
	}
</style>
