import { redirect } from '@sveltejs/kit';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ url }) => {
	if (url.hostname === '127.0.0.1' || url.hostname === 'localhost') {
		throw redirect(303, '/');
	}
	throw redirect(303, '/cdn-cgi/access/logout');
};
