import { claimNextJob, getEnv } from '#lib/server/db';
import { jsonResponse, requireWorkerAuth } from '#lib/server/worker-auth';
import type { RequestHandler } from './$types';

export const POST: RequestHandler = async ({ request }) => {
	const env = getEnv();
	const authError = requireWorkerAuth(request, env);
	if (authError) return authError;

	const job = await claimNextJob(env);
	return jsonResponse({ job });
};
