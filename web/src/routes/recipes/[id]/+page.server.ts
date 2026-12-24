import { error } from '@sveltejs/kit';
import { getEnv, getRecipe } from '#lib/server/db';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ params, url }) => {
	const env = getEnv();
	const recipe = await getRecipe(env, params.id);
	if (!recipe) {
		error(404, 'Recipe not found');
	}
	return { recipe, saved: url.searchParams.get('saved') === '1' };
};
