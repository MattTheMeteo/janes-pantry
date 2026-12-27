import { checkDbHealth, getEnv } from '#lib/server/db';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async () => {
	try {
		const ok = await checkDbHealth(getEnv());
		return new Response(JSON.stringify({ ok }), {
			status: ok ? 200 : 503,
			headers: {
				'content-type': 'application/json',
				'cache-control': 'no-store'
			}
		});
	} catch {
		return new Response(JSON.stringify({ ok: false }), {
			status: 503,
			headers: {
				'content-type': 'application/json',
				'cache-control': 'no-store'
			}
		});
	}
};
