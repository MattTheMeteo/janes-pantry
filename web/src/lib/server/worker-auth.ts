export type WorkerAuthEnv = Env & {
	CF_ACCESS_AUD?: string;
	CF_ACCESS_TEAM_DOMAIN?: string;
};

const MIN_WORKER_TOKEN_LENGTH = 16;
const ACCESS_JWKS_TTL_MS = 60 * 60 * 1000;

interface AccessJwk {
	kid?: string;
	kty?: string;
	n?: string;
	e?: string;
}

interface CachedJwks {
	fetchedAt: number;
	keys: Map<string, AccessJwk>;
}

const jwksCache = new Map<string, CachedJwks>();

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

function trimmed(value: string | undefined): string {
	return typeof value === 'string' ? value.trim() : '';
}

function jsonError(error: string, status: number): Response {
	return new Response(JSON.stringify({ error }), {
		status,
		headers: { 'content-type': 'application/json' }
	});
}

function unauthorized(): Response {
	return jsonError('Unauthorized', 401);
}

function base64UrlToBytes(value: string): Uint8Array<ArrayBuffer> {
	const base64 = value.replace(/-/g, '+').replace(/_/g, '/');
	const padded = base64 + '='.repeat((4 - (base64.length % 4)) % 4);
	const binary = atob(padded);
	const buffer = new ArrayBuffer(binary.length);
	const bytes = new Uint8Array(buffer);
	for (let i = 0; i < binary.length; i += 1) {
		bytes[i] = binary.charCodeAt(i);
	}
	return bytes;
}

function decodeJwtJson<T>(part: string): T | null {
	try {
		const bytes = base64UrlToBytes(part);
		return JSON.parse(new TextDecoder().decode(bytes)) as T;
	} catch {
		return null;
	}
}

function normalizeTeamDomain(teamDomain: string): string {
	return teamDomain
		.trim()
		.replace(/^https?:\/\//i, '')
		.replace(/\/+$/, '');
}

async function fetchAccessKeys(teamDomain: string): Promise<Map<string, AccessJwk>> {
	const response = await fetch(`https://${teamDomain}/cdn-cgi/access/certs`, {
		headers: { accept: 'application/json' }
	});
	if (!response.ok) {
		throw new Error(`Failed to fetch Cloudflare Access certs (${response.status})`);
	}
	const body = (await response.json()) as { keys?: AccessJwk[] };
	if (!body || !Array.isArray(body.keys)) {
		throw new Error('Cloudflare Access certs response did not include keys');
	}
	const keys = new Map<string, AccessJwk>();
	for (const key of body.keys) {
		if (key?.kid && key.kty === 'RSA' && key.n && key.e) {
			keys.set(key.kid, key);
		}
	}
	if (keys.size === 0) {
		throw new Error('Cloudflare Access certs response did not include RSA signing keys');
	}
	return keys;
}

async function getAccessKeys(teamDomain: string, refresh = false): Promise<Map<string, AccessJwk>> {
	const now = Date.now();
	const cached = jwksCache.get(teamDomain);
	if (!refresh && cached && now - cached.fetchedAt < ACCESS_JWKS_TTL_MS) {
		return cached.keys;
	}
	const keys = await fetchAccessKeys(teamDomain);
	jwksCache.set(teamDomain, { fetchedAt: now, keys });
	return keys;
}

/**
 * Verify a Cloudflare Access JWT from the `Cf-Access-Jwt-Assertion` header (or a raw token).
 * Returns true when Access verification is disabled (CF_ACCESS_AUD unset) or the JWT is valid.
 */
export async function verifyAccessJwt(
	input: Request | string,
	env: WorkerAuthEnv
): Promise<boolean> {
	const expectedAud = trimmed(env.CF_ACCESS_AUD);
	if (!expectedAud) {
		return true;
	}
	const rawTeamDomain = trimmed(env.CF_ACCESS_TEAM_DOMAIN);
	const teamDomain = normalizeTeamDomain(rawTeamDomain);
	if (!teamDomain) {
		return false;
	}

	const assertion =
		typeof input === 'string'
			? input.trim()
			: trimmed(input.headers.get('cf-access-jwt-assertion') ?? '');
	if (!assertion) {
		return false;
	}

	const parts = assertion.split('.');
	if (parts.length !== 3) {
		return false;
	}

	const header = decodeJwtJson<{ alg?: string; kid?: string }>(parts[0]);
	const payload = decodeJwtJson<{ aud?: string | string[]; exp?: number }>(parts[1]);
	if (!header || !payload || header.alg !== 'RS256' || !header.kid) {
		return false;
	}

	const audiences = Array.isArray(payload.aud) ? payload.aud : [payload.aud];
	if (!audiences.includes(expectedAud)) {
		return false;
	}
	if (typeof payload.exp !== 'number' || !Number.isFinite(payload.exp)) {
		return false;
	}
	const nowSeconds = Math.floor(Date.now() / 1000);
	if (payload.exp <= nowSeconds) {
		return false;
	}

	try {
		let keys = await getAccessKeys(teamDomain);
		let jwk = keys.get(header.kid);
		if (!jwk) {
			const cached = jwksCache.get(teamDomain);
			if (!cached || Date.now() - cached.fetchedAt > 60_000) {
				keys = await getAccessKeys(teamDomain, true);
				jwk = keys.get(header.kid);
			}
		}
		if (!jwk?.n || !jwk.e) {
			return false;
		}

		const cryptoKey = await crypto.subtle.importKey(
			'jwk',
			{
				kty: 'RSA',
				n: jwk.n,
				e: jwk.e,
				alg: 'RS256',
				ext: true
			},
			{ name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' },
			false,
			['verify']
		);
		const data = new TextEncoder().encode(`${parts[0]}.${parts[1]}`);
		const signature = base64UrlToBytes(parts[2]);
		return await crypto.subtle.verify('RSASSA-PKCS1-v1_5', cryptoKey, signature, data);
	} catch {
		return false;
	}
}

export function requireWorkerAuth(request: Request, env: WorkerAuthEnv): Response | null {
	const token = trimmed(env.WORKER_TOKEN);
	if (token.length < MIN_WORKER_TOKEN_LENGTH) {
		return jsonError('Worker token is not configured properly', 503);
	}

	const authorization = request.headers.get('authorization') ?? '';
	if (!timingSafeEqualStrings(authorization, `Bearer ${token}`)) {
		return unauthorized();
	}

	const accessAud = trimmed(env.CF_ACCESS_AUD);
	if (accessAud) {
		if (!trimmed(env.CF_ACCESS_TEAM_DOMAIN)) {
			return jsonError('Cloudflare Access is not configured properly', 503);
		}
		const assertion = trimmed(request.headers.get('cf-access-jwt-assertion') ?? '');
		if (!assertion) {
			return unauthorized();
		}
	}

	return null;
}

/**
 * Async variant that also performs full Cloudflare Access JWT verification when configured.
 * Route handlers currently use the synchronous `requireWorkerAuth` and can adopt this once
 * they can await auth checks.
 */
export async function requireWorkerAuthAsync(
	request: Request,
	env: WorkerAuthEnv
): Promise<Response | null> {
	const syncError = requireWorkerAuth(request, env);
	if (syncError) {
		return syncError;
	}
	if (!trimmed(env.CF_ACCESS_AUD)) {
		return null;
	}
	const valid = await verifyAccessJwt(request, env);
	return valid ? null : unauthorized();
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
