import { failJob, getEnv } from '#lib/server/db';
import { jsonResponse, requireWorkerAuthAsync } from '#lib/server/worker-auth';
import type { RequestHandler } from './$types';

export const POST: RequestHandler = async ({ request, params }) => {
	const env = getEnv();
	const authError = await requireWorkerAuthAsync(request, env);
	if (authError) return authError;

	let message = 'OCR worker failed.';
	try {
		const body = (await request.json()) as { error?: string };
		if (body.error) message = body.error;
	} catch {
		// Keep the default error message for malformed bodies.
	}

	await failJob(env, params.id, message);
	return jsonResponse({ ok: true });
};
