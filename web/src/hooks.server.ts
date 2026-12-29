import type { Handle } from '@sveltejs/kit/hooks';
import { resolveClerkRequest } from '#lib/server/clerk-auth';
import { getEnv } from '#lib/server/db';

type SecurityEnv = Env & { CLERK_FRONTEND_API?: string };

const FALLBACK_CLERK_ORIGIN = 'https://*.clerk.accounts.dev';

function normalizeOrigin(value: string | undefined): string | null {
	const trimmed = value?.trim();
	if (!trimmed) return null;
	try {
		const url = new URL(trimmed.includes('://') ? trimmed : `https://${trimmed}`);
		if (url.protocol !== 'https:' && url.protocol !== 'http:') return null;
		return url.origin;
	} catch {
		return null;
	}
}

function decodePublishableKeyOrigin(publishableKey: string | undefined): string | null {
	const key = publishableKey?.trim();
	if (!key) return null;
	const match = /^pk_(?:test|live)_(.+)$/.exec(key);
	if (!match) return null;
	try {
		const raw = match[1].replace(/-/g, '+').replace(/_/g, '/');
		const padded = raw + '='.repeat((4 - (raw.length % 4)) % 4);
		const decoded = atob(padded);
		const host = decoded
			.split('$')[0]
			?.trim()
			.replace(/^https?:\/\//, '');
		if (!host || !/^[a-z0-9.-]+$/i.test(host)) return null;
		return normalizeOrigin(host);
	} catch {
		return null;
	}
}

function resolveClerkOrigin(env: SecurityEnv): string {
	return (
		normalizeOrigin(env.CLERK_FRONTEND_API) ??
		decodePublishableKeyOrigin(env.CLERK_PUBLISHABLE_KEY) ??
		FALLBACK_CLERK_ORIGIN
	);
}

function buildCsp(env: SecurityEnv): string {
	const clerkOrigin = resolveClerkOrigin(env);
	return [
		"default-src 'self'",
		`script-src 'self' 'unsafe-inline' ${clerkOrigin} https://challenges.cloudflare.com https://*.protect.clerk.com`,
		"style-src 'self' 'unsafe-inline'",
		`img-src 'self' data: blob: https://img.clerk.com ${clerkOrigin}`,
		`connect-src 'self' ${clerkOrigin} https://challenges.cloudflare.com https://*.protect.clerk.com:* https://clerk-telemetry.com https://*.clerk-telemetry.com`,
		`frame-src 'self' ${clerkOrigin} https://challenges.cloudflare.com https://*.protect.clerk.com`,
		`child-src 'self' blob: ${clerkOrigin} https://challenges.cloudflare.com https://*.protect.clerk.com`,
		"worker-src 'self' blob:",
		"font-src 'self'",
		"object-src 'none'",
		"base-uri 'self'",
		"frame-ancestors 'none'"
	].join('; ');
}

function getSetCookieHeaders(headers: Headers | undefined): string[] {
	if (!headers) return [];
	const withGetSetCookie = headers as Headers & { getSetCookie?: () => string[] };
	if (typeof withGetSetCookie.getSetCookie === 'function') {
		const cookies = withGetSetCookie.getSetCookie();
		if (cookies.length > 0) return cookies;
	}
	const single = headers.get('set-cookie');
	return single ? [single] : [];
}

function applySecurityHeaders(headers: Headers, isHttps: boolean): void {
	if (!headers.has('x-content-type-options')) {
		headers.set('x-content-type-options', 'nosniff');
	}
	if (!headers.has('referrer-policy')) {
		headers.set('referrer-policy', 'strict-origin-when-cross-origin');
	}
	if (!headers.has('x-frame-options')) {
		headers.set('x-frame-options', 'DENY');
	}
	if (!headers.has('permissions-policy')) {
		headers.set('permissions-policy', 'camera=(), microphone=(), geolocation=()');
	}
	if (!headers.has('x-robots-tag')) {
		headers.set('x-robots-tag', 'noindex, nofollow');
	}
	if (isHttps && !headers.has('strict-transport-security')) {
		headers.set('strict-transport-security', 'max-age=31536000; includeSubDomains');
	}
}

export const handle: Handle = async ({ event, resolve }) => {
	const pathname = event.url.pathname;
	const isHttps = event.url.protocol === 'https:';
	const env = getEnv() as SecurityEnv;
	let authHeaders: Headers | undefined;

	if (pathname.startsWith('/api/worker/') || pathname === '/api/health') {
		event.locals.user = null;
	} else {
		const authResult = await resolveClerkRequest(event.request, env);
		authHeaders = authResult.headers;
		if (authHeaders?.get('location')) {
			const headers = new Headers(authHeaders);
			headers.set('cache-control', 'no-store');
			applySecurityHeaders(headers, isHttps);
			return new Response(null, { status: 307, headers });
		}
		event.locals.user = authResult.user;
	}

	const response = await resolve(event);

	for (const cookie of getSetCookieHeaders(authHeaders)) {
		response.headers.append('set-cookie', cookie);
	}

	applySecurityHeaders(response.headers, isHttps);

	if (
		!response.headers.has('cache-control') &&
		(event.locals.user || pathname.startsWith('/api/worker/'))
	) {
		response.headers.set('cache-control', 'private, no-store');
	}

	const contentType = response.headers.get('content-type')?.toLowerCase() ?? '';
	if (!response.headers.has('content-security-policy') && contentType.includes('text/html')) {
		response.headers.set('content-security-policy', buildCsp(env));
	}

	return response;
};
