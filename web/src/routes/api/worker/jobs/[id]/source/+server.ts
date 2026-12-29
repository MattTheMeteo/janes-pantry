import { error } from '@sveltejs/kit';
import { getEnv, getJobObject } from '#lib/server/db';
import { requireWorkerAuthAsync } from '#lib/server/worker-auth';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ request, params }) => {
	const env = getEnv();
	const authError = await requireWorkerAuthAsync(request, env);
	if (authError) return authError;

	const result = await getJobObject(env, params.id);
	if (!result?.body) {
		error(404, 'Upload file not found');
	}

	const headers = new Headers();
	headers.set('content-type', result.contentType || 'application/octet-stream');
	headers.set(
		'content-disposition',
		`attachment; filename="${result.filename.replace(/[\r\n"\\]/g, '')}"`
	);
	headers.set('cache-control', 'private, no-store');
	return new Response(result.body.body, { headers });
};
