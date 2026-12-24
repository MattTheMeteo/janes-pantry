import { fail, redirect } from '@sveltejs/kit';
import {
	createUploadJob,
	getEnv,
	hasAllowedUploadSuffix,
	MAX_UPLOAD_BYTES,
	sanitizeFilename
} from '#lib/server/db';
import type { Actions } from './$types';

export const actions: Actions = {
	default: async ({ request }) => {
		const env = getEnv();
		const formData = await request.formData();
		const files = formData
			.getAll('files')
			.filter((entry): entry is File => entry instanceof File && entry.size > 0);

		if (files.length === 0) {
			return fail(400, { error: 'Choose at least one image or PDF to upload.' });
		}

		for (const file of files) {
			const name = sanitizeFilename(file.name);
			if (!hasAllowedUploadSuffix(name)) {
				return fail(400, {
					error: `${name} is not a supported file type. Upload JPG, PNG, HEIC, TIFF, WebP, BMP, or PDF.`
				});
			}
			if (file.size > MAX_UPLOAD_BYTES) {
				return fail(400, { error: `${name} is larger than the 50 MB upload limit.` });
			}
		}

		let uploaded = 0;
		try {
			for (const file of files) {
				await createUploadJob(env, file);
				uploaded += 1;
			}
		} catch (error) {
			const detail = error instanceof Error ? error.message : 'Upload failed.';
			return fail(500, {
				error: uploaded
					? `Uploaded ${uploaded} file(s), then failed on the next one: ${detail}`
					: detail
			});
		}

		throw redirect(303, `/activity?uploaded=${uploaded}`);
	}
};
