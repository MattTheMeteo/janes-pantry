import { getEnv, getJobCounts, listRecipes } from '#lib/server/db';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async () => {
	const env = getEnv();
	const [recipes, jobCounts] = await Promise.all([
		listRecipes(env),
		getJobCounts(env)
	]);

	return { recipes, jobCounts };
};
