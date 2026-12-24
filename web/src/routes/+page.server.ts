import { getEnv, getJobCounts, listRecipes, searchRecipes } from '#lib/server/db';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ url }) => {
	const env = getEnv();
	const query = (url.searchParams.get('q') ?? '').trim();
	const [allRecipes, jobCounts] = await Promise.all([
		listRecipes(env),
		getJobCounts(env)
	]);
	const recipes = query ? await searchRecipes(env, query) : allRecipes;

	return { recipes, jobCounts, query, featured: allRecipes[0] ?? null };
};
