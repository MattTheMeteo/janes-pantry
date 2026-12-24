CREATE VIRTUAL TABLE IF NOT EXISTS recipes_fts USING fts5(
	recipe_id UNINDEXED,
	title,
	body,
	tokenize = 'unicode61 remove_diacritics 2'
);

-- Backfill existing recipes into the full-text index.
DELETE FROM recipes_fts;

INSERT INTO recipes_fts (recipe_id, title, body)
SELECT
	r.id,
	r.title,
	COALESCE(
		(
			SELECT group_concat(b.text, char(10))
			FROM recipe_blocks b
			WHERE b.recipe_id = r.id
		),
		''
	)
FROM recipes r;
