ALTER TABLE recipes ADD COLUMN author TEXT NOT NULL DEFAULT 'Jane Moore';

CREATE TABLE IF NOT EXISTS recipe_edits (
	id TEXT PRIMARY KEY,
	recipe_id TEXT NOT NULL REFERENCES recipes (id) ON DELETE CASCADE,
	editor_name TEXT NOT NULL,
	edited_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_recipe_edits_recipe
	ON recipe_edits (recipe_id, edited_at DESC);

CREATE TABLE IF NOT EXISTS recipe_comments (
	id TEXT PRIMARY KEY,
	recipe_id TEXT NOT NULL REFERENCES recipes (id) ON DELETE CASCADE,
	author TEXT NOT NULL,
	body TEXT NOT NULL,
	created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_recipe_comments_recipe
	ON recipe_comments (recipe_id, created_at ASC);
