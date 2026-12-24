export function requireWorkerAuth(request: Request, env: Env): Response | null {
	if (!env.WORKER_TOKEN) {
		return new Response(JSON.stringify({ error: 'WORKER_TOKEN is not configured' }), {
			status: 503,
			headers: { 'content-type': 'application/json' }
		});
	}

	const authorization = request.headers.get('authorization') ?? '';
	if (authorization !== `Bearer ${env.WORKER_TOKEN}`) {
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
