import { error } from '@sveltejs/kit';
import { getEnv, getRecipeImageKey } from '#lib/server/db';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ params, request }) => {
	const env = getEnv();
	const key = await getRecipeImageKey(env, params.id);
	if (!key) {
		error(404, 'No original image is stored for this recipe');
	}

	const object = await env.BUCKET.get(key);
	if (!object) {
		error(404, 'Original image not found');
	}

	const ifNoneMatch = request.headers.get('if-none-match');
	if (ifNoneMatch && ifNoneMatch === object.httpEtag) {
		return new Response(null, {
			status: 304,
			headers: {
				etag: object.httpEtag,
				'cache-control': 'private, max-age=3600'
			}
		});
	}

	const headers = new Headers();
	object.writeHttpMetadata(headers);
	headers.delete('content-disposition');
	headers.delete('content-language');
	const rawType = headers.get('content-type')?.toLowerCase() ?? '';
	if (!rawType.startsWith('image/') && rawType !== 'application/pdf') {
		headers.set('content-type', 'application/octet-stream');
	} else if (rawType.includes('svg')) {
		headers.set('content-type', 'application/octet-stream');
	}
	headers.set('etag', object.httpEtag);
	headers.set('cache-control', 'private, max-age=3600');
	headers.set('x-content-type-options', 'nosniff');
	headers.set('content-security-policy', "default-src 'none'; sandbox");

	return new Response(object.body, { headers });
};
