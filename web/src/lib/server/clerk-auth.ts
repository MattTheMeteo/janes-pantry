import { createClerkClient } from '@clerk/backend';

export interface AuthUser {
	id: string;
	email: string;
	name: string;
	role: 'admin' | 'member';
	isAdmin: boolean;
}

export interface ClerkAuthResult {
	user: AuthUser | null;
	headers?: Headers;
}

interface CachedUser {
	user: AuthUser;
	cachedAt: number;
}

type ExtendedEnv = Env & {
	ALLOWED_ORIGINS?: string;
	CLERK_JWT_KEY?: string;
	ADMIN_EMAILS?: string;
	CLERK_FRONTEND_API?: string;
};

interface SessionClaimIdentity {
	email?: string;
	name?: string;
	role?: unknown;
	hasRoleInfo: boolean;
}

const USER_CACHE_TTL_MS = 5 * 60 * 1000;
const MAX_USER_CACHE_ENTRIES = 200;
const userCache = new Map<string, CachedUser>();

function nameFromEmail(email: string): string {
	const local = email.split('@')[0] ?? '';
	return local
		.split(/[._-]+/)
		.filter(Boolean)
		.map((part) => part[0].toUpperCase() + part.slice(1))
		.join(' ');
}

function parseAdminEmails(raw: string | undefined): Set<string> {
	const emails = new Set<string>();
	for (const part of (raw ?? '').split(',')) {
		const email = part.trim().toLowerCase();
		if (email) emails.add(email);
	}
	return emails;
}

function readPublicMetadataRole(metadata: unknown): unknown {
	if (!metadata || typeof metadata !== 'object') return undefined;
	return (metadata as Record<string, unknown>).role;
}

function computeIsAdmin(role: unknown, email: string, adminEmails: Set<string>): boolean {
	if (role === 'admin') return true;
	const normalizedEmail = email.trim().toLowerCase();
	return normalizedEmail !== '' && adminEmails.has(normalizedEmail);
}

function readSessionClaimIdentity(claims: unknown): SessionClaimIdentity {
	if (!claims || typeof claims !== 'object') return { hasRoleInfo: false };
	const record = claims as Record<string, unknown>;

	const email =
		typeof record.email === 'string' && record.email.trim() ? record.email.trim() : undefined;
	let name: string | undefined;
	if (typeof record.name === 'string' && record.name.trim()) {
		name = record.name.trim();
	} else if (typeof record.full_name === 'string' && record.full_name.trim()) {
		name = record.full_name.trim();
	} else if (typeof record.fullName === 'string' && record.fullName.trim()) {
		name = record.fullName.trim();
	}

	let role: unknown;
	let hasRoleInfo = false;
	if ('role' in record) {
		role = record.role;
		hasRoleInfo = true;
	}
	const publicMetadata =
		record.public_metadata !== undefined ? record.public_metadata : record.publicMetadata;
	if (publicMetadata && typeof publicMetadata === 'object') {
		hasRoleInfo = true;
		const metadataRole = readPublicMetadataRole(publicMetadata);
		if (metadataRole !== undefined || role === undefined) {
			role = metadataRole;
		}
	}

	return { email, name, role, hasRoleInfo };
}

function readCachedUser(userId: string, now: number): AuthUser | null {
	const cached = userCache.get(userId);
	if (!cached) return null;
	if (now - cached.cachedAt >= USER_CACHE_TTL_MS) {
		userCache.delete(userId);
		return null;
	}
	return cached.user;
}

function cacheUser(userId: string, user: AuthUser, now: number): void {
	userCache.delete(userId);
	for (const [key, entry] of userCache) {
		if (now - entry.cachedAt >= USER_CACHE_TTL_MS) {
			userCache.delete(key);
		}
	}
	while (userCache.size >= MAX_USER_CACHE_ENTRIES) {
		const oldestKey = userCache.keys().next().value;
		if (oldestKey === undefined) break;
		userCache.delete(oldestKey);
	}
	userCache.set(userId, { user, cachedAt: now });
}

export async function resolveClerkRequest(request: Request, rawEnv: Env): Promise<ClerkAuthResult> {
	const env = rawEnv as ExtendedEnv;
	const secretKey = env.CLERK_SECRET_KEY?.trim();
	const publishableKey = env.CLERK_PUBLISHABLE_KEY?.trim();
	if (!secretKey || !publishableKey) {
		return { user: null };
	}

	const clerkClient = createClerkClient({
		secretKey,
		publishableKey,
		jwtKey: env.CLERK_JWT_KEY?.trim() || undefined
	});
	const adminEmails = parseAdminEmails(env.ADMIN_EMAILS);
	const authorizedParties = env.ALLOWED_ORIGINS?.split(',')
		.map((origin) => origin.trim())
		.filter(Boolean);
	const authOptions =
		authorizedParties && authorizedParties.length > 0 ? { authorizedParties } : undefined;

	try {
		const requestState = await clerkClient.authenticateRequest(request, authOptions);
		const headers = requestState.headers;

		if (requestState.status === 'handshake') {
			return { user: null, headers };
		}

		if (!requestState.isAuthenticated) {
			return { user: null, headers };
		}

		const auth = requestState.toAuth();
		const userId = auth.userId;
		if (!userId) {
			return { user: null, headers };
		}

		const now = Date.now();
		const claimIdentity = readSessionClaimIdentity(auth.sessionClaims);
		if (claimIdentity.email && claimIdentity.hasRoleInfo) {
			const email = claimIdentity.email;
			const isAdmin = computeIsAdmin(claimIdentity.role, email, adminEmails);
			const user: AuthUser = {
				id: userId,
				email,
				name: claimIdentity.name || nameFromEmail(email),
				role: isAdmin ? 'admin' : 'member',
				isAdmin
			};
			return { user, headers };
		}

		const cached = readCachedUser(userId, now);
		if (cached) {
			return { user: cached, headers };
		}

		const clerkUser = await clerkClient.users.getUser(userId);
		const emailAddresses = clerkUser.emailAddresses ?? [];
		let primaryEmail = '';
		if (emailAddresses.length > 0) {
			const primary =
				emailAddresses.find((e) => e.id === clerkUser.primaryEmailAddressId) ?? emailAddresses[0];
			if (primary.verification?.status !== 'verified') {
				return { user: null, headers };
			}
			primaryEmail = primary.emailAddress;
		}

		const fullName =
			[clerkUser.firstName, clerkUser.lastName].filter(Boolean).join(' ').trim() ||
			clerkUser.username ||
			(primaryEmail ? nameFromEmail(primaryEmail) : '');
		const isAdmin = computeIsAdmin(
			readPublicMetadataRole(clerkUser.publicMetadata),
			primaryEmail,
			adminEmails
		);

		const user: AuthUser = {
			id: userId,
			email: primaryEmail,
			name: fullName,
			role: isAdmin ? 'admin' : 'member',
			isAdmin
		};
		cacheUser(userId, user, now);
		return { user, headers };
	} catch (err) {
		console.error('Clerk auth failed:', err instanceof Error ? err.message : 'unknown');
		return { user: null };
	}
}
