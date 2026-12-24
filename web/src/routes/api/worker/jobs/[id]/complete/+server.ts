import {
	completeJob,
	failJob,
	getEnv,
	type WorkerPagePayload
} from '#lib/server/db';
import { jsonResponse, requireWorkerAuth } from '#lib/server/worker-auth';
import type { RequestHandler } from './$types';

export const POST: RequestHandler = async ({ request, params }) => {
	const env = getEnv();
	const authError = requireWorkerAuth(request, env);
	if (authError) return authError;

	let body: { pages?: WorkerPagePayload[] };
	try {
		body = (await request.json()) as { pages?: WorkerPagePayload[] };
	} catch {
		return jsonResponse({ error: 'Request body must be JSON.' }, { status: 400 });
	}

	try {
		const recipeIds = await completeJob(env, params.id, body.pages ?? []);
		return jsonResponse({ ok: true, recipe_ids: recipeIds });
	} catch (error) {
		const message = error instanceof Error ? error.message : String(error);
		await failJob(env, params.id, message).catch(() => undefined);
		return jsonResponse({ error: message }, { status: 400 });
	}
};
