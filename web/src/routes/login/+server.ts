import { redirect } from '@sveltejs/kit';
import type { RequestHandler } from './$types';

function safeNext(raw: string | null): string {
	if (!raw || !raw.startsWith('/') || raw.startsWith('//')) {
		return '/';
	}
	return raw;
}

export const GET: RequestHandler = async ({ url }) => {
	throw redirect(303, safeNext(url.searchParams.get('next')));
};
