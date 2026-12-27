import { createClerkClient } from '@clerk/backend';

export interface AuthUser {
	id: string;
	email: string;
	name: string;
}

export interface ClerkAuthResult {
	user: AuthUser | null;
	handshakeResponse?: Response;
}

interface CachedUser {
	user: AuthUser;
	cachedAt: number;
}

const USER_CACHE_TTL_MS = 5 * 60 * 1000;
const userCache = new Map<string, CachedUser>();

function nameFromEmail(email: string): string {
	const local = email.split('@')[0] ?? '';
	return local
		.split(/[._-]+/)
		.filter(Boolean)
		.map((part) => part[0].toUpperCase() + part.slice(1))
		.join(' ');
}

export async function resolveClerkRequest(
	request: Request,
	env: Env
): Promise<ClerkAuthResult> {
	const secretKey = env.CLERK_SECRET_KEY?.trim();
	const publishableKey = env.CLERK_PUBLISHABLE_KEY?.trim();
	if (!secretKey || !publishableKey) {
		return { user: null };
	}

	const clerkClient = createClerkClient({ secretKey, publishableKey });

	try {
		const requestState = await clerkClient.authenticateRequest(request);

		if (requestState.status === 'handshake') {
			return {
				user: null,
				handshakeResponse: new Response(null, {
					status: 307,
					headers: requestState.headers
				})
			};
		}

		if (!requestState.isAuthenticated) {
			return { user: null };
		}

		const auth = requestState.toAuth();
		const userId = auth.userId;
		if (!userId) {
			return { user: null };
		}

		const now = Date.now();
		const cached = userCache.get(userId);
		if (cached && now - cached.cachedAt < USER_CACHE_TTL_MS) {
			return { user: cached.user };
		}

		const clerkUser = await clerkClient.users.getUser(userId);
		const primaryEmail =
			clerkUser.emailAddresses.find((e) => e.id === clerkUser.primaryEmailAddressId)
				?.emailAddress ??
			clerkUser.emailAddresses[0]?.emailAddress ??
			'';
		const fullName =
			[clerkUser.firstName, clerkUser.lastName].filter(Boolean).join(' ').trim() ||
			clerkUser.username ||
			(primaryEmail ? nameFromEmail(primaryEmail) : '');

		const user: AuthUser = {
			id: userId,
			email: primaryEmail,
			name: fullName
		};
		userCache.set(userId, { user, cachedAt: now });
		return { user };
	} catch {
		return { user: null };
	}
}
