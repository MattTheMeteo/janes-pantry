import type { Handle } from '@sveltejs/kit/hooks';
import { resolveAccessUser } from '#lib/server/access-auth';
import { getEnv } from '#lib/server/db';

export const handle: Handle = async ({ event, resolve }) => {
	event.locals.user = await resolveAccessUser(event.request, event.url, getEnv());
	return resolve(event);
};
