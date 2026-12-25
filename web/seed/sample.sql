-- Optional sample recipe for first-run UI testing.
INSERT OR REPLACE INTO recipes (
	id,
	title,
	author,
	source_filename,
	original_key,
	markdown,
	preview,
	source_page_number,
	source_page_count,
	created_at,
	updated_at
) VALUES (
	'sample-cornbread',
	'Grandma''s Cornbread',
	'Jane Moore',
	'sample.jpg',
	'',
	'# Grandma''s Cornbread

1 cup cornmeal
1 cup flour
2 eggs
1 cup buttermilk
Pinch of salt
Bake at 400 degrees F for 25 minutes.',
	'1 cup cornmeal · 1 cup flour · 2 eggs · 1 cup buttermilk · Bake at 400°F for 25 minutes.',
	1,
	1,
	'2026-12-24T15:00:00.000Z',
	'2026-12-24T15:00:00.000Z'
);

DELETE FROM recipe_blocks WHERE recipe_id = 'sample-cornbread';

INSERT INTO recipe_blocks (recipe_id, block_index, label, block_order, bbox_json, text) VALUES
	('sample-cornbread', 0, 'header', 1, '[0,0,0,0]', 'Jane''s Pantry'),
	('sample-cornbread', 1, 'header', 2, '[0,0,0,0]', 'Handwritten recipe card'),
	('sample-cornbread', 2, 'paragraph_title', 3, '[0,0,0,0]', 'Grandma''s Cornbread'),
	('sample-cornbread', 3, 'text', 4, '[0,0,0,0]', '1 cup cornmeal'),
	('sample-cornbread', 4, 'text', 5, '[0,0,0,0]', '1 cup flour'),
	('sample-cornbread', 5, 'text', 6, '[0,0,0,0]', '2 eggs'),
	('sample-cornbread', 6, 'text', 7, '[0,0,0,0]', '1 cup buttermilk'),
	('sample-cornbread', 7, 'text', 8, '[0,0,0,0]', 'Pinch of salt'),
	('sample-cornbread', 8, 'text', 9, '[0,0,0,0]', 'Bake at 400 degrees F for 25 minutes');

DELETE FROM recipes_fts WHERE recipe_id = 'sample-cornbread';

INSERT INTO recipes_fts (recipe_id, title, body) VALUES (
	'sample-cornbread',
	'Grandma''s Cornbread',
	'Jane''s Pantry' || char(10) ||
	'Handwritten recipe card' || char(10) ||
	'Grandma''s Cornbread' || char(10) ||
	'1 cup cornmeal' || char(10) ||
	'1 cup flour' || char(10) ||
	'2 eggs' || char(10) ||
	'1 cup buttermilk' || char(10) ||
	'Pinch of salt' || char(10) ||
	'Bake at 400 degrees F for 25 minutes'
);
