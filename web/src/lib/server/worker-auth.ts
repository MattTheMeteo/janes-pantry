function timingSafeEqualStrings(a: string, b: string): boolean {
	const encoder = new TextEncoder();
	const aBytes = encoder.encode(a);
	const bBytes = encoder.encode(b);
	if (aBytes.byteLength !== bBytes.byteLength) {
		return false;
	}
	const subtle = crypto.subtle as SubtleCrypto & {
		timingSafeEqual?: (a: ArrayBufferView, b: ArrayBufferView) => boolean;
	};
	if (typeof subtle.timingSafeEqual === 'function') {
		return subtle.timingSafeEqual(aBytes, bBytes);
	}
	let diff = 0;
	for (let i = 0; i < aBytes.byteLength; i += 1) {
		diff |= aBytes[i] ^ bBytes[i];
	}
	return diff === 0;
}

export function requireWorkerAuth(request: Request, env: Env): Response | null {
	if (!env.WORKER_TOKEN) {
		return new Response(JSON.stringify({ error: 'WORKER_TOKEN is not configured' }), {
			status: 503,
			headers: { 'content-type': 'application/json' }
		});
	}

	const authorization = request.headers.get('authorization') ?? '';
	if (!timingSafeEqualStrings(authorization, `Bearer ${env.WORKER_TOKEN}`)) {
		return new Response(JSON.stringify({ error: 'Unauthorized' }), {
			status: 401,
			headers: { 'content-type': 'application/json' }
		});
	}

	return null;
}

export function jsonResponse(data: unknown, init: ResponseInit = {}): Response {
	return new Response(JSON.stringify(data), {
		...init,
		headers: {
			'content-type': 'application/json',
			...init.headers
		}
	});
}
