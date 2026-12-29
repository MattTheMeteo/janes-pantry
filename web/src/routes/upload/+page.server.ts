import { fail, redirect } from '@sveltejs/kit';
import { createUploadJob, getEnv, MAX_UPLOAD_BYTES } from '#lib/server/db';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ locals }) => {
	if (!locals.user) {
		throw redirect(303, '/login?next=/upload');
	}
	return { maxUploadBytes: MAX_UPLOAD_BYTES };
};

export const actions: Actions = {
	default: async ({ request, locals }) => {
		if (!locals.user) {
			return fail(401, { error: 'Family sign-in is required to upload recipes.' });
		}

		const contentLengthHeader = request.headers.get('content-length');
		if (contentLengthHeader !== null) {
			const contentLength = Number(contentLengthHeader);
			if (Number.isFinite(contentLength) && contentLength > MAX_UPLOAD_BYTES + 1024 * 1024) {
				return fail(413, { error: 'Upload is too large. Maximum file size is 25 MB.' });
			}
		}

		const env = getEnv();
		const formData = await request.formData();
		const files = formData
			.getAll('file')
			.filter(
				(entry): entry is File => entry instanceof File && (entry.name.length > 0 || entry.size > 0)
			);

		if (files.length === 0) {
			return fail(400, { error: 'Choose an image or PDF to upload.' });
		}

		if (files.length > 1) {
			return fail(400, { error: 'Please upload one recipe at a time for now.' });
		}

		try {
			await createUploadJob(env, files[0], locals.user.id);
		} catch (error) {
			const detail = error instanceof Error ? error.message : 'Upload failed.';
			const lowerDetail = detail.toLowerCase();
			const isSizeError =
				lowerDetail.includes('too large') ||
				lowerDetail.includes('larger than') ||
				lowerDetail.includes(' mb');
			const isClientError =
				isSizeError ||
				detail.includes('not a supported') ||
				detail.includes('not a valid') ||
				lowerDetail.includes('empty');
			return fail(isSizeError ? 413 : isClientError ? 400 : 500, { error: detail });
		}

		throw redirect(303, '/activity?uploaded=1');
	}
};
