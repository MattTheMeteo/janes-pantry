import { error, fail, redirect } from '@sveltejs/kit';
import {
	deleteRecipe,
	getEnv,
	getRecipe,
	listMealTypes,
	RecipeConflictError,
	updateRecipe,
	type RecipeEditBlock
} from '#lib/server/db';
import type { Actions, PageServerLoad } from './$types';

const MAX_TITLE_LENGTH = 160;

export const load: PageServerLoad = async ({ params, locals }) => {
	if (!locals.user) {
		throw redirect(303, `/login?next=${encodeURIComponent(`/recipes/${params.id}/edit`)}`);
	}
	const env = getEnv();
	const [recipe, updatedRow, mealTypes] = await Promise.all([
		getRecipe(env, params.id),
		env.DB.prepare('SELECT updated_at FROM recipes WHERE id = ?')
			.bind(params.id)
			.first<{ updated_at: string }>(),
		listMealTypes(env)
	]);
	if (!recipe || !updatedRow) {
		error(404, 'Recipe not found');
	}
	return {
		recipe: { ...recipe, updated_at: updatedRow.updated_at },
		mealTypes,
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
		const mealType = String(formData.get('mealType') ?? '');
		const box = String(formData.get('recipeBox') ?? '');
		const editorName = String(formData.get('editorName') ?? '');
		const texts = formData.getAll('text').map((value) => String(value));
		const labels = formData.getAll('label').map((value) => String(value));
		const orders = formData.getAll('order').map((value) => String(value));
		const boxes = formData.getAll('box').map((value) => String(value));
		const expectedUpdatedAtRaw = formData.get('expectedUpdatedAt');
		const expectedUpdatedAt =
			typeof expectedUpdatedAtRaw === 'string' && expectedUpdatedAtRaw !== ''
				? expectedUpdatedAtRaw
				: undefined;

		if (!locals.user) {
			return fail(401, {
				error: 'Family sign-in is required to edit recipes.',
				title,
				author,
				mealType,
				box,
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
				mealType,
				box,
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

		const trimmedTitle = title.trim();
		if (!trimmedTitle) {
			return fail(400, {
				error: 'Recipe title cannot be empty.',
				title,
				author,
				mealType,
				box,
				editorName,
				blocks
			});
		}
		if (trimmedTitle.length > MAX_TITLE_LENGTH) {
			return fail(400, {
				error: `Recipe title must be ${MAX_TITLE_LENGTH} characters or fewer.`,
				title,
				author,
				mealType,
				box,
				editorName,
				blocks
			});
		}

		const env = getEnv();
		try {
			await updateRecipe(env, params.id, {
				title,
				author,
				mealType,
				box,
				editorName,
				blocks,
				userId: locals.user.id,
				expectedUpdatedAt
			});
		} catch (err) {
			if (err instanceof RecipeConflictError) {
				return fail(409, {
					error:
						'Someone else saved changes to this recipe while you were editing. Reload to see the latest version before saving again.',
					title,
					author,
					mealType,
					box,
					editorName,
					blocks
				});
			}
			return fail(400, {
				error: err instanceof Error ? err.message : 'Could not save recipe.',
				title,
				author,
				mealType,
				box,
				editorName,
				blocks
			});
		}

		throw redirect(303, `/recipes/${encodeURIComponent(params.id)}?saved=1`);
	},

	delete: async ({ params, locals }) => {
		if (!locals.user) {
			return fail(401, { error: 'Family sign-in is required to delete recipes.' });
		}
		if (!locals.user.isAdmin) {
			return fail(403, { error: 'Only an admin can delete recipes.' });
		}
		const env = getEnv();
		const deleted = await deleteRecipe(env, params.id);
		if (!deleted) {
			return fail(404, { error: 'Recipe not found.' });
		}
		throw redirect(303, '/');
	}
};
