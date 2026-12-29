import { getEnv } from '#lib/server/db';
import type { LayoutServerLoad } from './$types';

export const load: LayoutServerLoad = async ({ locals }) => {
	const env = getEnv();
	return {
		user: locals.user
			? {
					id: locals.user.id,
					email: locals.user.email,
					name: locals.user.name,
					role: locals.user.role,
					isAdmin: locals.user.isAdmin
				}
			: null,
		clerkPublishableKey: env.CLERK_PUBLISHABLE_KEY?.trim() || ''
	};
};
