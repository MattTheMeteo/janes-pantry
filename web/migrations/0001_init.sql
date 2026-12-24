PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS recipes (
	id TEXT PRIMARY KEY,
	title TEXT NOT NULL,
	source_filename TEXT NOT NULL,
	original_key TEXT NOT NULL DEFAULT '',
	markdown TEXT NOT NULL DEFAULT '',
	preview TEXT NOT NULL DEFAULT '',
	source_page_number INTEGER NOT NULL DEFAULT 1,
	source_page_count INTEGER NOT NULL DEFAULT 1,
	created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
	updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now'))
);

CREATE INDEX IF NOT EXISTS idx_recipes_created_at ON recipes (created_at DESC);

CREATE TABLE IF NOT EXISTS recipe_blocks (
	id INTEGER PRIMARY KEY AUTOINCREMENT,
	recipe_id TEXT NOT NULL REFERENCES recipes (id) ON DELETE CASCADE,
	block_index INTEGER NOT NULL,
	label TEXT NOT NULL DEFAULT '',
	block_order INTEGER,
	bbox_json TEXT NOT NULL DEFAULT '[]',
	text TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_recipe_blocks_recipe
	ON recipe_blocks (recipe_id, block_index);

CREATE TABLE IF NOT EXISTS upload_jobs (
	id TEXT PRIMARY KEY,
	filename TEXT NOT NULL,
	content_type TEXT NOT NULL DEFAULT 'application/octet-stream',
	object_key TEXT NOT NULL,
	status TEXT NOT NULL DEFAULT 'queued'
		CHECK (status IN ('queued', 'processing', 'done', 'failed')),
	error TEXT,
	recipe_id TEXT,
	created_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
	updated_at TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ', 'now')),
	claimed_at TEXT,
	completed_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_upload_jobs_status
	ON upload_jobs (status, created_at);
