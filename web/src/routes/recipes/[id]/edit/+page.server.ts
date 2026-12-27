import { error, fail, redirect } from '@sveltejs/kit';
import {
	deleteRecipe,
	getEnv,
	getRecipe,
	updateRecipe,
	type RecipeEditBlock
} from '#lib/server/db';
import type { Actions, PageServerLoad } from './$types';

export const load: PageServerLoad = async ({ params, locals }) => {
	if (!locals.user) {
		throw redirect(
			303,
			`/login?next=${encodeURIComponent(`/recipes/${params.id}/edit`)}`
		);
	}
	const env = getEnv();
	const recipe = await getRecipe(env, params.id);
	if (!recipe) {
		error(404, 'Recipe not found');
	}
	return {
		recipe,
		defaultUserName: locals.user.name
	};
};

function parseBox(raw: string): number[] {
	try {
		const parsed = JSON.parse(raw);
		if (
			Array.isArray(parsed) &&
			parsed.every((value) => typeof value === 'number' && Number.isFinite(value))
		) {
			return parsed;
		}
	} catch {
		// Ignore malformed hidden metadata and keep an empty box.
	}
	return [];
}

function parseOrder(raw: string): number | null {
	if (raw.trim() === '') return null;
	const value = Number(raw);
	return Number.isFinite(value) ? value : null;
}

export const actions: Actions = {
	save: async ({ request, params, locals }) => {
		const formData = await request.formData();
		const title = String(formData.get('title') ?? '');
		const author = String(formData.get('author') ?? '');
		const editorName = String(formData.get('editorName') ?? '');
		const texts = formData.getAll('text').map((value) => String(value));
		const labels = formData.getAll('label').map((value) => String(value));
		const orders = formData.getAll('order').map((value) => String(value));
		const boxes = formData.getAll('box').map((value) => String(value));

		if (!locals.user) {
			return fail(401, {
				error: 'Family sign-in is required to edit recipes.',
				title,
				author,
				editorName,
				blocks: [] as RecipeEditBlock[]
			});
		}

		if (
			texts.length !== labels.length ||
			texts.length !== orders.length ||
			texts.length !== boxes.length
		) {
			return fail(400, {
				error: 'The edit form was inconsistent. Please try again.',
				title,
				author,
				editorName,
				blocks: [] as RecipeEditBlock[]
			});
		}

		const blocks: RecipeEditBlock[] = texts.map((text, index) => ({
			label: labels[index] ?? '',
			order: parseOrder(orders[index] ?? ''),
			box: parseBox(boxes[index] ?? '[]'),
			text
		}));

		const env = getEnv();
		try {
			await updateRecipe(env, params.id, { title, author, editorName, blocks });
		} catch (err) {
			return fail(400, {
				error: err instanceof Error ? err.message : 'Could not save recipe.',
				title,
				author,
				editorName,
				blocks
			});
		}

		throw redirect(303, `/recipes/${params.id}?saved=1`);
	},

	delete: async ({ params, locals }) => {
		if (!locals.user) {
			return fail(401, { error: 'Family sign-in is required to delete recipes.' });
		}
		const env = getEnv();
		const deleted = await deleteRecipe(env, params.id);
		if (!deleted) {
			return fail(404, { error: 'Recipe not found.' });
		}
		throw redirect(303, '/');
	}
};
