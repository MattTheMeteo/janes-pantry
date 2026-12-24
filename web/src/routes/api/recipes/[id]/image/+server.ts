import { error } from '@sveltejs/kit';
import { getEnv, getRecipeOriginalKey } from '#lib/server/db';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ params }) => {
	const env = getEnv();
	const key = await getRecipeOriginalKey(env, params.id);
	if (!key) {
		error(404, 'No original image is stored for this recipe');
	}

	const object = await env.BUCKET.get(key);
	if (!object) {
		error(404, 'Original image not found');
	}

	const headers = new Headers();
	object.writeHttpMetadata(headers);
	headers.set('etag', object.httpEtag);
	headers.set('cache-control', 'private, max-age=3600');

	return new Response(object.body, { headers });
};
