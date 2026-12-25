import { error, fail, redirect } from '@sveltejs/kit';
import {
	addRecipeComment,
	getAccessUserName,
	getEnv,
	getRecipe,
	listRecipeComments,
	listRecipeEdits,
	listSiblingPages
} from '#lib/server/db';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ params, url, request }) => {
	const env = getEnv();
	const recipe = await getRecipe(env, params.id);
	if (!recipe) {
		error(404, 'Recipe not found');
	}
	const [edits, comments, siblings] = await Promise.all([
		listRecipeEdits(env, recipe.id),
		listRecipeComments(env, recipe.id),
		listSiblingPages(env, recipe.original_key)
	]);
	return {
		recipe,
		edits,
		comments,
		siblings,
		defaultUserName: getAccessUserName(request),
		saved: url.searchParams.get('saved') === '1',
		commented: url.searchParams.get('commented') === '1'
	};
};

export const actions: Actions = {
	default: async ({ request, params }) => {
		const env = getEnv();
		const formData = await request.formData();
		const commentAuthor = String(formData.get('commentAuthor') ?? '');
		const commentBody = String(formData.get('commentBody') ?? '');

		try {
			await addRecipeComment(env, params.id, commentAuthor, commentBody);
		} catch (err) {
			return fail(400, {
				error: err instanceof Error ? err.message : 'Could not add comment.',
				commentAuthor,
				commentBody
			});
		}

		throw redirect(303, `/recipes/${params.id}?commented=1#comments`);
	}
};
