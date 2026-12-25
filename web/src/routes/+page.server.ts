import { getEnv, getJobCounts, listRecipes, searchRecipes } from '#lib/server/db';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ url }) => {
	const env = getEnv();
	const query = (url.searchParams.get('q') ?? '').trim();
	const recipesPromise = query ? searchRecipes(env, query) : listRecipes(env);
	const [recipes, jobCounts] = await Promise.all([recipesPromise, getJobCounts(env)]);

	return { recipes, jobCounts, query };
};
