import { getEnv } from '#lib/server/db';
import type { LayoutServerLoad } from './$types';

export const load: LayoutServerLoad = async ({ locals }) => {
	const env = getEnv();
	return {
		user: locals.user,
		clerkPublishableKey: env.CLERK_PUBLISHABLE_KEY?.trim() || ''
	};
};
