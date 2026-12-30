import { normalizeRecipeBox } from '#lib/recipes';
import {
	countRecipes,
	getEnv,
	getJobCounts,
	listAuthors,
	listBoxes,
	listMealTypes,
	listRecipes,
	searchRecipes,
	type RecipeSummary
} from '#lib/server/db';
import type { PageServerLoad } from './$types';

const PAGE_SIZE = 60;

function parsePageParam(value: string | null): number {
	if (!value) return 1;
	const parsed = Number(value);
	if (!Number.isInteger(parsed) || parsed < 1) return 1;
	return parsed;
}

function stripPrivateFields(recipes: RecipeSummary[], isSignedIn: boolean): RecipeSummary[] {
	if (isSignedIn) return recipes;
	return recipes.map((recipe) => ({ ...recipe, source_filename: '' }));
}

export const load: PageServerLoad = async ({ url, locals }) => {
	const env = getEnv();
	const query = (url.searchParams.get('q') ?? '').trim();
	const author = (url.searchParams.get('author') ?? '').trim();
	const box = normalizeRecipeBox(url.searchParams.get('box'));
	const mealType = (url.searchParams.get('meal_type') ?? '').trim();
	const isSignedIn = Boolean(locals.user);
	const filters = {
		author: author || undefined,
		box: box || undefined,
		mealType: mealType || undefined
	};

	if (query) {
		const [recipes, jobCounts, authors, boxes, mealTypes] = await Promise.all([
			searchRecipes(env, query, filters),
			isSignedIn ? getJobCounts(env) : Promise.resolve(null),
			listAuthors(env),
			listBoxes(env),
			listMealTypes(env)
		]);

		return {
			recipes: stripPrivateFields(recipes, isSignedIn),
			jobCounts,
			authors,
			boxes,
			mealTypes,
			query,
			author,
			box,
			mealType,
			page: 1,
			totalPages: 1,
			totalCount: recipes.length
		};
	}

	const [totalCount, jobCounts, authors, boxes, mealTypes] = await Promise.all([
		countRecipes(env, filters),
		isSignedIn ? getJobCounts(env) : Promise.resolve(null),
		listAuthors(env),
		listBoxes(env),
		listMealTypes(env)
	]);
	const totalPages = Math.max(1, Math.ceil(totalCount / PAGE_SIZE));
	const page = Math.min(Math.max(parsePageParam(url.searchParams.get('page')), 1), totalPages);
	const recipes = await listRecipes(env, filters, {
		limit: PAGE_SIZE,
		offset: (page - 1) * PAGE_SIZE
	});

	return {
		recipes: stripPrivateFields(recipes, isSignedIn),
		jobCounts,
		authors,
		boxes,
		mealTypes,
		query,
		author,
		box,
		mealType,
		page,
		totalPages,
		totalCount
	};
};
