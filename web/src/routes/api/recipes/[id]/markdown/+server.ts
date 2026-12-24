import { error } from '@sveltejs/kit';
import { getEnv, getRecipe } from '#lib/server/db';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ params }) => {
	const env = getEnv();
	const recipe = await getRecipe(env, params.id);
	if (!recipe) {
		error(404, 'Recipe not found');
	}

	const filename = `${recipe.title.replace(/[^a-zA-Z0-9._ -]+/g, '_')}.md`;
	return new Response(recipe.markdown, {
		headers: {
			'content-type': 'text/markdown; charset=utf-8',
			'content-disposition': `attachment; filename="${filename}"`
		}
	});
};
