import { fail, redirect } from '@sveltejs/kit';
import { deleteJob, getEnv, getJobCounts, listJobs, retryJob } from '#lib/server/db';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ url, locals }) => {
	if (!locals.user) {
		throw redirect(303, '/login?next=/activity');
	}
	const env = getEnv();
	const [jobs, counts] = await Promise.all([listJobs(env), getJobCounts(env)]);
	const uploaded = Number.parseInt(url.searchParams.get('uploaded') ?? '0', 10) || 0;
	return { jobs, counts, uploaded };
};

export const actions: Actions = {
	retry: async ({ request, locals }) => {
		if (!locals.user) {
			return fail(401, { error: 'Family sign-in is required.' });
		}
		const formData = await request.formData();
		const jobId = String(formData.get('jobId') ?? '').trim();
		if (!jobId) {
			return fail(400, { error: 'Missing job ID.' });
		}
		await retryJob(getEnv(), jobId);
		return { message: 'Job re-queued for reading.' };
	},

	delete: async ({ request, locals }) => {
		if (!locals.user) {
			return fail(401, { error: 'Family sign-in is required.' });
		}
		const formData = await request.formData();
		const jobId = String(formData.get('jobId') ?? '').trim();
		if (!jobId) {
			return fail(400, { error: 'Missing job ID.' });
		}
		await deleteJob(getEnv(), jobId);
		return { message: 'Job removed from the queue.' };
	}
};
