import { redirect } from '@sveltejs/kit';
import type { PageServerLoad } from './$types';

function safeNext(raw: string | null, origin: string): string {
	if (!raw || !raw.startsWith('/') || raw.startsWith('//') || raw.includes('\\')) {
		return '/';
	}
	try {
		const parsed = new URL(raw, origin);
		if (
			parsed.origin !== origin ||
			parsed.pathname === '/login' ||
			parsed.pathname.startsWith('/login/')
		) {
			return '/';
		}
		return `${parsed.pathname}${parsed.search}${parsed.hash}`;
	} catch {
		return '/';
	}
}

export const load: PageServerLoad = async ({ url, locals }) => {
	const next = safeNext(url.searchParams.get('next'), url.origin);
	if (locals.user) {
		throw redirect(303, next);
	}
	return { next };
};
