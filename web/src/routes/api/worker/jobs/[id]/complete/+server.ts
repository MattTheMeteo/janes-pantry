import {
	completeJob,
	failJob,
	getEnv,
	WorkerValidationError,
	type WorkerPagePayload
} from '#lib/server/db';
import { jsonResponse, requireWorkerAuthAsync } from '#lib/server/worker-auth';
import type { RequestHandler } from './$types';

interface CompleteRequestBody {
	pages?: WorkerPagePayload[];
	claim_token?: string;
}

export const POST: RequestHandler = async ({ request, params }) => {
	const env = getEnv();
	const authError = await requireWorkerAuthAsync(request, env);
	if (authError) return authError;

	let body: CompleteRequestBody;
	try {
		body = (await request.json()) as CompleteRequestBody;
	} catch {
		return jsonResponse({ error: 'Request body must be JSON.' }, { status: 400 });
	}

	try {
		const recipeIds = await completeJob(env, params.id, {
			pages: body.pages ?? [],
			claim_token: typeof body.claim_token === 'string' ? body.claim_token : ''
		});
		return jsonResponse({ ok: true, recipe_ids: recipeIds });
	} catch (error) {
		if (error instanceof WorkerValidationError) {
			const message = error.message;
			await failJob(env, params.id, message).catch(() => undefined);
			return jsonResponse({ error: message }, { status: 400 });
		}
		const errorName = error instanceof Error ? error.name : 'UnknownError';
		const errorMessage = error instanceof Error ? error.message : String(error);
		console.error(
			`Worker job ${params.id} completion failed (${errorName}):`,
			errorMessage.slice(0, 500)
		);
		return jsonResponse({ error: 'Internal error completing job' }, { status: 500 });
	}
};
