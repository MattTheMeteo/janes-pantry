-- Audit attribution columns for users.
ALTER TABLE recipe_comments ADD COLUMN user_id TEXT NOT NULL DEFAULT '';
ALTER TABLE recipe_edits ADD COLUMN user_id TEXT NOT NULL DEFAULT '';
ALTER TABLE upload_jobs ADD COLUMN user_id TEXT NOT NULL DEFAULT '';

-- Worker claim ownership token.
ALTER TABLE upload_jobs ADD COLUMN claim_token TEXT NOT NULL DEFAULT '';

-- Lookup and performance indexes.
CREATE INDEX IF NOT EXISTS idx_recipes_original_page
	ON recipes (original_key, source_page_number);
CREATE INDEX IF NOT EXISTS idx_recipes_author_created
	ON recipes (author, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_upload_jobs_created
	ON upload_jobs (created_at DESC);
CREATE INDEX IF NOT EXISTS idx_upload_jobs_object_key
	ON upload_jobs (object_key);
CREATE INDEX IF NOT EXISTS idx_upload_jobs_recipe_id
	ON upload_jobs (recipe_id);
CREATE INDEX IF NOT EXISTS idx_upload_jobs_claimed_at
	ON upload_jobs (claimed_at);
CREATE INDEX IF NOT EXISTS idx_recipe_comments_user_id
	ON recipe_comments (user_id);
