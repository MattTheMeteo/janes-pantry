import { error } from '@sveltejs/kit';
import { getEnv, getRecipe } from '#lib/server/db';
import type { RequestHandler } from './$types';

export const GET: RequestHandler = async ({ params }) => {
	const env = getEnv();
	const recipe = await getRecipe(env, params.id);
	if (!recipe) {
		error(404, 'Recipe not found');
	}

	const safeTitle = recipe.title
		.replace(/[\r\n"\\]/g, '')
		.replace(/[^a-zA-Z0-9._ -]+/g, '_')
		.trim();
	const filename = `${safeTitle || 'recipe'}.md`;
	return new Response(recipe.markdown, {
		headers: {
			'content-type': 'text/markdown; charset=utf-8',
			'content-disposition': `attachment; filename="${filename}"`,
			'cache-control': 'private, no-cache'
		}
	});
};
