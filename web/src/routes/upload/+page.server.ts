import { fail, redirect } from '@sveltejs/kit';
import { createUploadJob, getEnv } from '#lib/server/db';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ locals }) => {
	if (!locals.user) {
		throw redirect(303, '/login?next=/upload');
	}
	return {};
};

export const actions: Actions = {
	default: async ({ request, locals }) => {
		if (!locals.user) {
			return fail(401, { error: 'Family sign-in is required to upload recipes.' });
		}

		const env = getEnv();
		const formData = await request.formData();
		const files = formData
			.getAll('file')
			.filter((entry): entry is File => entry instanceof File && entry.size > 0);

		if (files.length === 0) {
			return fail(400, { error: 'Choose an image or PDF to upload.' });
		}

		if (files.length > 1) {
			return fail(400, { error: 'Please upload one recipe at a time for now.' });
		}

		try {
			await createUploadJob(env, files[0]);
		} catch (error) {
			const detail = error instanceof Error ? error.message : 'Upload failed.';
			const isClientError =
				detail.includes('not a supported') ||
				detail.includes('empty') ||
				detail.includes('50 MB');
			return fail(isClientError ? 400 : 500, { error: detail });
		}

		throw redirect(303, '/activity?uploaded=1');
	}
};
