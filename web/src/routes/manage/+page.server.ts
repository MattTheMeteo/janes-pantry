import { error, fail, redirect } from '@sveltejs/kit';
import { getEnv, getManageOverview, renameAuthor } from '#lib/server/db';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ locals }) => {
	if (!locals.user) {
		throw redirect(303, '/login?next=/manage');
	}
	if (!locals.user.isAdmin) {
		throw error(403, 'Admin access required');
	}
	const overview = await getManageOverview(getEnv());
	return { overview };
};

export const actions: Actions = {
	renameAuthor: async ({ request, locals }) => {
		if (!locals.user) {
			return fail(401, { error: 'Family sign-in is required.' });
		}
		if (!locals.user.isAdmin) {
			return fail(403, { error: 'Admin access required.' });
		}
		const formData = await request.formData();
		const fromAuthor = String(formData.get('fromAuthor') ?? '');
		const toAuthor = String(formData.get('toAuthor') ?? '');

		try {
			const updated = await renameAuthor(getEnv(), fromAuthor, toAuthor);
			return {
				message: `Updated ${updated} recipe${updated === 1 ? '' : 's'} from “${fromAuthor.trim()}” to “${toAuthor.trim()}”.`
			};
		} catch (err) {
			return fail(400, {
				error: err instanceof Error ? err.message : 'Could not rename author.',
				fromAuthor,
				toAuthor
			});
		}
	}
};
