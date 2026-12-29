<script lang="ts">
	import FlowerMark from '#lib/components/FlowerMark.svelte';
	import { getClerk } from '#lib/clerk';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	let loadError = $state('');
	let loopDetected = $state(false);
	let signingOut = $state(false);
	let signOutError = $state('');

	function retryGuardKey(next: string): string {
		return `clerk-login-retry:${next}`;
	}

	function readRetryGuard(key: string): boolean {
		try {
			return sessionStorage.getItem(key) === '1';
		} catch {
			return true;
		}
	}

	function writeRetryGuard(key: string): boolean {
		try {
			sessionStorage.setItem(key, '1');
			return true;
		} catch {
			return false;
		}
	}

	function clearRetryGuard(key: string): void {
		try {
			sessionStorage.removeItem(key);
		} catch {
			// Ignore storage access errors.
		}
	}

	async function signOutAndRetry() {
		if (signingOut || !data.clerkPublishableKey) return;
		signingOut = true;
		signOutError = '';
		try {
			const clerk = await getClerk(data.clerkPublishableKey);
			await clerk.signOut();
			clearRetryGuard(retryGuardKey(data.next));
			window.location.reload();
		} catch (err) {
			signOutError = err instanceof Error ? err.message : 'Could not sign out. Please try again.';
			signingOut = false;
		}
	}

	function mountSignIn(node: HTMLDivElement) {
		if (!data.clerkPublishableKey) return;
		let active = true;
		let mountedClerk: Awaited<ReturnType<typeof getClerk>> | null = null;
		const guardKey = retryGuardKey(data.next);

		void getClerk(data.clerkPublishableKey)
			.then(async (clerk) => {
				if (!active) return;
				if (clerk.isSignedIn) {
					await clerk.session?.getToken();
					if (!active) return;
					if (readRetryGuard(guardKey)) {
						loopDetected = true;
						return;
					}
					if (!writeRetryGuard(guardKey)) {
						loopDetected = true;
						return;
					}
					window.location.assign(data.next);
					return;
				}
				clearRetryGuard(guardKey);
				clerk.mountSignIn(node, {
					routing: 'hash',
					forceRedirectUrl: data.next,
					fallbackRedirectUrl: data.next
				});
				mountedClerk = clerk;
			})
			.catch((err) => {
				if (!active) return;
				loadError = err instanceof Error ? err.message : 'Could not load the sign-in form.';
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
	{:else if loopDetected}
		<div class="notice loop-notice" role="alert">
			<p>You're already signed in, but we couldn't open that page. Sign out and try again.</p>
			{#if signOutError}
				<p class="loop-error">{signOutError}</p>
			{/if}
			<button type="button" class="retry-button" onclick={signOutAndRetry} disabled={signingOut}>
				{signingOut ? 'Signing out…' : 'Sign out and try again'}
			</button>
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

	.loop-notice {
		width: 100%;
		display: grid;
		gap: 10px;
		justify-items: start;
		line-height: 1.5;
	}

	.loop-notice p {
		margin: 0;
	}

	.loop-error {
		color: var(--red);
	}

	.retry-button {
		border: 1px solid rgba(123, 46, 61, 0.35);
		border-radius: 4px;
		background: var(--card);
		color: var(--ink);
		padding: 8px 14px;
		font-weight: 600;
		cursor: pointer;
	}

	.retry-button:disabled {
		opacity: 0.65;
		cursor: progress;
	}
</style>
