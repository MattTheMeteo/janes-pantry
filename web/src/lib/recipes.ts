const HIDDEN_BLOCK_LABELS = new Set(['header', 'footer', 'number', 'header_image', 'footer_image']);

const TITLE_BLOCK_LABELS = new Set(['doc_title', 'paragraph_title', 'title']);

export const RECIPE_BOXES = ['brown', 'green'] as const;
export type RecipeBox = (typeof RECIPE_BOXES)[number];

export function normalizeRecipeBox(value: string | null | undefined): RecipeBox | '' {
	const normalized = (value ?? '').trim().toLowerCase();
	if (normalized === 'brown' || normalized === 'green') {
		return normalized;
	}
	return '';
}

export function formatRecipeBox(value: string | null | undefined): string {
	const normalized = normalizeRecipeBox(value);
	if (normalized === 'brown') return 'Brown box';
	if (normalized === 'green') return 'Green box';
	return '';
}

export function isHiddenChromeBlock(label: string): boolean {
	return HIDDEN_BLOCK_LABELS.has(label);
}

const DATE_FORMATTER = new Intl.DateTimeFormat('en-US', {
	month: 'short',
	day: 'numeric',
	year: 'numeric',
	timeZone: 'UTC'
});

const RELATIVE_FORMATTER = new Intl.RelativeTimeFormat('en-US', {
	numeric: 'auto'
});

export function filterVisibleBlocks<T extends { text: string; label: string }>(
	blocks: T[],
	title: string
): T[] {
	const visible = blocks.filter(
		(block) => block.text.trim().length > 0 && !HIDDEN_BLOCK_LABELS.has(block.label)
	);
	// Never strip the only visible block: the recipe would render as empty.
	if (visible.length <= 1) return visible;

	const normalizedTitle = title.trim().toLowerCase();
	const titleIndex = visible.findIndex(
		(block) => block.text.trim().toLowerCase() === normalizedTitle
	);
	if (titleIndex === -1) return visible;

	const titleBlock = visible[titleIndex];
	const shouldStripTitle = TITLE_BLOCK_LABELS.has(titleBlock.label) || titleIndex === 0;

	if (!shouldStripTitle) return visible;
	return visible.filter((_, index) => index !== titleIndex);
}

export function formatDate(value: string): string {
	const parsed = new Date(value);
	if (Number.isNaN(parsed.getTime())) {
		return value.slice(0, 10);
	}
	return DATE_FORMATTER.format(parsed);
}

export function formatRelativeTime(value: string | null): string {
	if (!value) return '—';
	const parsed = new Date(value);
	if (Number.isNaN(parsed.getTime())) {
		return value.replace('T', ' ').slice(0, 16);
	}
	const diffSeconds = Math.round((parsed.getTime() - Date.now()) / 1000);
	const abs = Math.abs(diffSeconds);
	if (abs < 60) return 'just now';
	if (abs < 3600) return RELATIVE_FORMATTER.format(Math.round(diffSeconds / 60), 'minute');
	if (abs < 86400) return RELATIVE_FORMATTER.format(Math.round(diffSeconds / 3600), 'hour');
	if (abs < 86400 * 7) return RELATIVE_FORMATTER.format(Math.round(diffSeconds / 86400), 'day');
	return DATE_FORMATTER.format(parsed);
}
