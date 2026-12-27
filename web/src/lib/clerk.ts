import type { Clerk } from '@clerk/clerk-js';

let clerkInstance: Clerk | null = null;
let loadPromise: Promise<Clerk> | null = null;
let loadedKey = '';

export async function getClerk(publishableKey: string): Promise<Clerk> {
	if (clerkInstance && loadedKey === publishableKey) {
		return clerkInstance;
	}
	if (loadPromise && loadedKey === publishableKey) {
		return loadPromise;
	}

	loadedKey = publishableKey;
	loadPromise = Promise.all([import('@clerk/clerk-js'), import('@clerk/ui')])
		.then(async ([{ Clerk: ClerkCtor }, { ui }]) => {
			const instance = new ClerkCtor(publishableKey);
			await instance.load({
				ui,
				signInUrl: '/login',
				afterSignOutUrl: '/'
			});
			clerkInstance = instance;
			return instance;
		})
		.catch((err) => {
			loadPromise = null;
			throw err;
		});

	return loadPromise;
}
