import type { Handle } from '@sveltejs/kit/hooks';
import { resolveClerkRequest } from '#lib/server/clerk-auth';
import { getEnv } from '#lib/server/db';

export const handle: Handle = async ({ event, resolve }) => {
	const pathname = event.url.pathname;
	if (pathname.startsWith('/api/worker/') || pathname === '/api/health') {
		event.locals.user = null;
	} else {
		const authResult = await resolveClerkRequest(event.request, getEnv());
		if (authResult.handshakeResponse) {
			return authResult.handshakeResponse;
		}
		event.locals.user = authResult.user;
	}

	const response = await resolve(event);
	if (!response.headers.has('x-content-type-options')) {
		response.headers.set('x-content-type-options', 'nosniff');
	}
	if (!response.headers.has('referrer-policy')) {
		response.headers.set('referrer-policy', 'strict-origin-when-cross-origin');
	}
	if (!response.headers.has('x-frame-options')) {
		response.headers.set('x-frame-options', 'DENY');
	}
	if (!response.headers.has('permissions-policy')) {
		response.headers.set('permissions-policy', 'camera=(), microphone=(), geolocation=()');
	}
	return response;
};
