export interface AccessUser {
	email: string;
	name: string;
}

interface JwkKey extends JsonWebKey {
	kid?: string;
}

interface CertsResponse {
	keys?: JwkKey[];
}

interface CachedCerts {
	keys: Map<string, CryptoKey>;
	fetchedAt: number;
}

const CERTS_TTL_MS = 10 * 60 * 1000;
let certsCache: CachedCerts | null = null;

function nameFromEmail(email: string): string {
	const local = email.split('@')[0] ?? '';
	return local
		.split(/[._-]+/)
		.filter(Boolean)
		.map((part) => part[0].toUpperCase() + part.slice(1))
		.join(' ');
}

function base64UrlToBytes(input: string): Uint8Array<ArrayBuffer> {
	const padded = input.replace(/-/g, '+').replace(/_/g, '/');
	const padLength = (4 - (padded.length % 4)) % 4;
	const binary = atob(padded + '='.repeat(padLength));
	const buffer = new ArrayBuffer(binary.length);
	const bytes = new Uint8Array(buffer);
	for (let i = 0; i < binary.length; i += 1) {
		bytes[i] = binary.charCodeAt(i);
	}
	return bytes;
}

function parseCookie(cookieHeader: string | null, name: string): string | null {
	if (!cookieHeader) return null;
	for (const part of cookieHeader.split(';')) {
		const idx = part.indexOf('=');
		if (idx === -1) continue;
		const key = part.slice(0, idx).trim();
		if (key === name) {
			return decodeURIComponent(part.slice(idx + 1).trim());
		}
	}
	return null;
}

async function getVerificationKey(
	teamDomain: string,
	kid: string,
	forceRefresh = false
): Promise<CryptoKey | null> {
	const now = Date.now();
	if (!forceRefresh && certsCache && now - certsCache.fetchedAt < CERTS_TTL_MS) {
		const existing = certsCache.keys.get(kid);
		if (existing) return existing;
	}

	const response = await fetch(`https://${teamDomain}/cdn-cgi/access/certs`);
	if (!response.ok) return null;
	const data = (await response.json()) as CertsResponse;
	const keys = new Map<string, CryptoKey>();

	for (const jwk of data.keys ?? []) {
		if (!jwk.kid || jwk.kty !== 'RSA') continue;
		try {
			const cryptoKey = await crypto.subtle.importKey(
				'jwk',
				jwk,
				{ name: 'RSASSA-PKCS1-v1_5', hash: 'SHA-256' },
				false,
				['verify']
			);
			keys.set(jwk.kid, cryptoKey);
		} catch {
			// Skip unsupported JWK entries.
		}
	}

	certsCache = { keys, fetchedAt: now };
	return keys.get(kid) ?? null;
}

async function verifyAccessJwt(
	token: string,
	teamDomain: string,
	expectedAud: string
): Promise<AccessUser | null> {
	const parts = token.split('.');
	if (parts.length !== 3) return null;
	const [headerB64, payloadB64, signatureB64] = parts;

	let header: { alg?: string; kid?: string };
	let payload: {
		aud?: string | string[];
		iss?: string;
		exp?: number;
		email?: string;
	};
	try {
		const decoder = new TextDecoder();
		header = JSON.parse(decoder.decode(base64UrlToBytes(headerB64)));
		payload = JSON.parse(decoder.decode(base64UrlToBytes(payloadB64)));
	} catch {
		return null;
	}

	if (header.alg !== 'RS256' || !header.kid) return null;

	const nowSeconds = Math.floor(Date.now() / 1000);
	if (typeof payload.exp !== 'number' || payload.exp <= nowSeconds) return null;

	const expectedIssuer = `https://${teamDomain}`;
	if (payload.iss !== expectedIssuer) return null;

	const audList = Array.isArray(payload.aud) ? payload.aud : payload.aud ? [payload.aud] : [];
	if (!audList.includes(expectedAud)) return null;

	const email = typeof payload.email === 'string' ? payload.email.trim() : '';
	if (!email) return null;

	let key = await getVerificationKey(teamDomain, header.kid, false);
	if (!key) {
		key = await getVerificationKey(teamDomain, header.kid, true);
	}
	if (!key) return null;

	const signingInput = new TextEncoder().encode(`${headerB64}.${payloadB64}`);
	const signature = base64UrlToBytes(signatureB64);
	const valid = await crypto.subtle.verify('RSASSA-PKCS1-v1_5', key, signature, signingInput);
	if (!valid) return null;

	return { email, name: nameFromEmail(email) };
}

export async function resolveAccessUser(
	request: Request,
	url: URL,
	env: Env
): Promise<AccessUser | null> {
	// Allow full family mode during local development without Cloudflare Access.
	if (url.hostname === '127.0.0.1' || url.hostname === 'localhost') {
		return { email: 'local@dev', name: '' };
	}

	const teamDomain = env.ACCESS_TEAM_DOMAIN?.trim();
	const expectedAud = env.ACCESS_AUD?.trim();
	if (!teamDomain || !expectedAud) {
		return null;
	}

	const token =
		request.headers.get('cf-access-jwt-assertion')?.trim() ||
		parseCookie(request.headers.get('cookie'), 'CF_Authorization');
	if (!token) return null;

	try {
		return await verifyAccessJwt(token, teamDomain, expectedAud);
	} catch {
		return null;
	}
}
