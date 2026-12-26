import { redirect } from '@sveltejs/kit';
import { getEnv, getJobCounts, listJobs } from '#lib/server/db';
import type { PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ url, locals }) => {
	if (!locals.user) {
		throw redirect(303, '/login?next=/activity');
	}
	const env = getEnv();
	const [jobs, counts] = await Promise.all([listJobs(env), getJobCounts(env)]);
	const uploaded = Number.parseInt(url.searchParams.get('uploaded') ?? '0', 10) || 0;
	return { jobs, counts, uploaded };
};
