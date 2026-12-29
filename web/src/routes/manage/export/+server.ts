import { exportPantryData, getEnv } from '#lib/server/db';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ locals }) => {
	if (!locals.user) {
		return new Response(JSON.stringify({ error: 'Family sign-in is required.' }), {
			status: 401,
			headers: { 'content-type': 'application/json', 'cache-control': 'private, no-store' }
		});
	}
	if (!locals.user.isAdmin) {
		return new Response(JSON.stringify({ error: 'Admin access required.' }), {
			status: 403,
			headers: { 'content-type': 'application/json', 'cache-control': 'private, no-store' }
		});
	}

	const payload = await exportPantryData(getEnv());
	const dateStamp = new Date().toISOString().slice(0, 10);

	return new Response(JSON.stringify(payload), {
		headers: {
			'content-type': 'application/json; charset=utf-8',
			'content-disposition': `attachment; filename="janes-pantry-export-${dateStamp}.json"`,
			'cache-control': 'private, no-store'
		}
	});
};
