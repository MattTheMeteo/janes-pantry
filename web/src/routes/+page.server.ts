import { getEnv, getJobCounts, listAuthors, listRecipes, searchRecipes } from '#lib/server/db';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ url, locals }) => {
	const env = getEnv();
	const query = (url.searchParams.get('q') ?? '').trim();
	const author = (url.searchParams.get('author') ?? '').trim();
	const recipesPromise = query
		? searchRecipes(env, query, author || undefined)
		: listRecipes(env, author || undefined);
	const [recipes, jobCounts, authors] = await Promise.all([
		recipesPromise,
		locals.user ? getJobCounts(env) : Promise.resolve(null),
		listAuthors(env)
	]);

	return { recipes, jobCounts, authors, query, author };
};
