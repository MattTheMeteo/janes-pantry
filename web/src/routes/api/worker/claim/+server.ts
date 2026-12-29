import { claimNextJob, getEnv } from '#lib/server/db';
import { jsonResponse, requireWorkerAuthAsync } from '#lib/server/worker-auth';
import type { RequestHandler } from './$types';

export const POST: RequestHandler = async ({ request }) => {
	const env = getEnv();
	const authError = await requireWorkerAuthAsync(request, env);
	if (authError) return authError;

	const job = await claimNextJob(env);
	return jsonResponse({ job });
};
