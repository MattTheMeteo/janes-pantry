ALTER TABLE recipes ADD COLUMN meal_type TEXT NOT NULL DEFAULT '';
ALTER TABLE recipes ADD COLUMN box TEXT NOT NULL DEFAULT '' CHECK (box IN ('', 'brown', 'green'));

CREATE INDEX IF NOT EXISTS idx_recipes_box_created
	ON recipes (box, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_recipes_meal_type_created
	ON recipes (meal_type, created_at DESC);
