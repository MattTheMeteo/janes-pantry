import { env as cloudflareEnv } from 'cloudflare:workers';

const ALLOWED_UPLOAD_MIME_TYPES: Record<string, string> = {
	'.bmp': 'image/bmp',
	'.heic': 'image/heic',
	'.heif': 'image/heif',
	'.jpeg': 'image/jpeg',
	'.jpg': 'image/jpeg',
	'.pdf': 'application/pdf',
	'.png': 'image/png',
	'.tif': 'image/tiff',
	'.tiff': 'image/tiff',
	'.webp': 'image/webp'
};

export const MAX_UPLOAD_BYTES = 50 * 1024 * 1024;
const STALE_CLAIM_MS = 15 * 60 * 1000;

export interface RecipeSummary {
	id: string;
	title: string;
	author: string;
	source_filename: string;
	preview: string;
	created_at: string;
	has_original: boolean;
	match_snippet?: string;
}

export interface RecipeBlock {
	block_index: number;
	label: string;
	block_order: number | null;
	bbox_json: string;
	text: string;
}

export interface RecipeSiblingPage {
	id: string;
	title: string;
	source_page_number: number;
}

export interface RecipeDetail extends RecipeSummary {
	original_key: string;
	display_key: string;
	markdown: string;
	source_page_number: number;
	source_page_count: number;
	blocks: RecipeBlock[];
}

export interface RecipeEditBlock {
	label: string;
	order: number | null;
	box: number[];
	text: string;
}

export interface RecipeEditInput {
	title: string;
	author: string;
	editorName: string;
	blocks: RecipeEditBlock[];
}

export interface RecipeEditSignature {
	id: string;
	editor_name: string;
	edited_at: string;
}

export interface RecipeComment {
	id: string;
	author: string;
	body: string;
	created_at: string;
}

export interface UploadJobRecord {
	id: string;
	filename: string;
	content_type: string;
	object_key: string;
	status: 'queued' | 'processing' | 'done' | 'failed';
	error: string | null;
	recipe_id: string | null;
	created_at: string;
	updated_at: string;
	claimed_at: string | null;
	completed_at: string | null;
}

export interface WorkerPagePayload {
	page_number?: number;
	page_count?: number;
	title?: string;
	preview?: string;
	markdown?: string;
	display_image_base64?: string;
	blocks: Array<{
		text?: string;
		label?: string;
		order?: number | null;
		box?: number[];
	}>;
}

export interface JobCounts {
	total: number;
	queued: number;
	processing: number;
	done: number;
	failed: number;
}

export function getEnv(): Env {
	return cloudflareEnv;
}

export function getAllowedUploadContentType(filename: string): string | null {
	const match = filename.toLowerCase().match(/\.[^.]+$/);
	if (!match) return null;
	return ALLOWED_UPLOAD_MIME_TYPES[match[0]] ?? null;
}

export function hasAllowedUploadSuffix(filename: string): boolean {
	return getAllowedUploadContentType(filename) !== null;
}

export function sanitizeFilename(filename: string): string {
	const base = filename.replace(/^.*[\\/]/, '').trim();
	const cleaned = base.replace(/[^a-zA-Z0-9._ -]+/g, '_');
	return cleaned || 'upload';
}

function normalizeBoolean(value: unknown): boolean {
	return value === true || value === 1 || value === '1';
}

export async function listAuthors(env: Env): Promise<string[]> {
	const { results } = await env.DB.prepare(
		`SELECT DISTINCT author FROM recipes WHERE TRIM(author) != '' ORDER BY author ASC`
	).all<{ author: string }>();
	return (results ?? []).map((row) => row.author);
}

export async function listRecipes(
	env: Env,
	author?: string
): Promise<RecipeSummary[]> {
	const trimmedAuthor = author?.trim();
	const stmt = trimmedAuthor
		? env.DB.prepare(
				`SELECT id, title, author, source_filename, preview, created_at,
					CASE WHEN display_key != '' OR original_key != '' THEN 1 ELSE 0 END AS has_original
				 FROM recipes
				 WHERE author = ?
				 ORDER BY created_at DESC`
			).bind(trimmedAuthor)
		: env.DB.prepare(
				`SELECT id, title, author, source_filename, preview, created_at,
					CASE WHEN display_key != '' OR original_key != '' THEN 1 ELSE 0 END AS has_original
				 FROM recipes
				 ORDER BY created_at DESC`
			);

	const { results } = await stmt.all<
		Omit<RecipeSummary, 'has_original'> & { has_original: unknown }
	>();

	return (results ?? []).map((row) => ({
		...row,
		has_original: normalizeBoolean(row.has_original)
	}));
}

function buildFtsQuery(query: string): string | null {
	const tokens = (query.match(/[\p{L}\p{N}]+/gu) ?? []).slice(0, 10);
	if (tokens.length === 0) return null;
	return tokens.map((token) => `${token}*`).join(' ');
}

export async function searchRecipes(
	env: Env,
	query: string,
	author?: string
): Promise<RecipeSummary[]> {
	const ftsQuery = buildFtsQuery(query);
	if (!ftsQuery) return [];

	const trimmedAuthor = author?.trim();
	const stmt = trimmedAuthor
		? env.DB.prepare(
				`SELECT r.id, r.title, r.author, r.source_filename, r.preview, r.created_at,
					CASE WHEN r.display_key != '' OR r.original_key != '' THEN 1 ELSE 0 END AS has_original,
					snippet(recipes_fts, 2, '«', '»', '…', 16) AS match_snippet,
					bm25(recipes_fts, 8.0, 1.0) AS rank
				 FROM recipes_fts
				 JOIN recipes r ON r.id = recipes_fts.recipe_id
				 WHERE recipes_fts MATCH ? AND r.author = ?
				 ORDER BY rank
				 LIMIT 100`
			).bind(ftsQuery, trimmedAuthor)
		: env.DB.prepare(
				`SELECT r.id, r.title, r.author, r.source_filename, r.preview, r.created_at,
					CASE WHEN r.display_key != '' OR r.original_key != '' THEN 1 ELSE 0 END AS has_original,
					snippet(recipes_fts, 2, '«', '»', '…', 16) AS match_snippet,
					bm25(recipes_fts, 8.0, 1.0) AS rank
				 FROM recipes_fts
				 JOIN recipes r ON r.id = recipes_fts.recipe_id
				 WHERE recipes_fts MATCH ?
				 ORDER BY rank
				 LIMIT 100`
			).bind(ftsQuery);

	const { results } = await stmt.all<
		Omit<RecipeSummary, 'has_original'> & {
			has_original: unknown;
			match_snippet: string | null;
			rank: number;
		}
	>();

	return (results ?? []).map((row) => ({
		id: row.id,
		title: row.title,
		author: row.author,
		source_filename: row.source_filename,
		preview: row.preview,
		created_at: row.created_at,
		has_original: normalizeBoolean(row.has_original),
		match_snippet: row.match_snippet ?? undefined
	}));
}

export async function getRecipe(
	env: Env,
	id: string
): Promise<RecipeDetail | null> {
	const recipe = await env.DB.prepare(
		`SELECT id, title, author, source_filename, preview, created_at,
			original_key, display_key, markdown, source_page_number, source_page_count,
			CASE WHEN display_key != '' OR original_key != '' THEN 1 ELSE 0 END AS has_original
		 FROM recipes
		 WHERE id = ?`
	).bind(id).first<
		Omit<RecipeDetail, 'has_original' | 'blocks'> & { has_original: unknown }
	>();

	if (!recipe) return null;

	const { results } = await env.DB.prepare(
		`SELECT block_index, label, block_order, bbox_json, text
		 FROM recipe_blocks
		 WHERE recipe_id = ?
		 ORDER BY block_index ASC`
	).bind(id).all<RecipeBlock>();

	return {
		...recipe,
		has_original: normalizeBoolean(recipe.has_original),
		blocks: results ?? []
	};
}

export async function listSiblingPages(
	env: Env,
	originalKey: string
): Promise<RecipeSiblingPage[]> {
	if (!originalKey) return [];
	const { results } = await env.DB.prepare(
		`SELECT id, title, source_page_number
		 FROM recipes
		 WHERE original_key = ?
		 ORDER BY source_page_number ASC, id ASC`
	).bind(originalKey).all<RecipeSiblingPage>();
	return results ?? [];
}

export async function getRecipeImageKey(
	env: Env,
	id: string
): Promise<string | null> {
	const row = await env.DB.prepare(
		'SELECT display_key, original_key FROM recipes WHERE id = ?'
	).bind(id).first<{ display_key: string; original_key: string }>();
	if (!row) return null;
	return row.display_key || row.original_key || null;
}

export async function listRecipeEdits(
	env: Env,
	recipeId: string
): Promise<RecipeEditSignature[]> {
	const { results } = await env.DB.prepare(
		`SELECT id, editor_name, edited_at
		 FROM recipe_edits
		 WHERE recipe_id = ?
		 ORDER BY edited_at DESC, id DESC
		 LIMIT 50`
	).bind(recipeId).all<RecipeEditSignature>();
	return results ?? [];
}

export async function listRecipeComments(
	env: Env,
	recipeId: string
): Promise<RecipeComment[]> {
	const { results } = await env.DB.prepare(
		`SELECT id, author, body, created_at
		 FROM recipe_comments
		 WHERE recipe_id = ?
		 ORDER BY created_at ASC, id ASC`
	).bind(recipeId).all<RecipeComment>();
	return results ?? [];
}

export async function addRecipeComment(
	env: Env,
	recipeId: string,
	authorInput: string,
	bodyInput: string
): Promise<void> {
	const author = authorInput.trim();
	const body = bodyInput.trim();
	if (!author) {
		throw new Error('Please enter your name with your comment.');
	}
	if (author.length > 80) {
		throw new Error('Name must be 80 characters or fewer.');
	}
	if (!body) {
		throw new Error('Comment cannot be empty.');
	}
	if (body.length > 2000) {
		throw new Error('Comment must be 2000 characters or fewer.');
	}

	const existing = await env.DB.prepare('SELECT id FROM recipes WHERE id = ?')
		.bind(recipeId)
		.first<{ id: string }>();
	if (!existing) {
		throw new Error('Recipe not found.');
	}

	await env.DB.prepare(
		`INSERT INTO recipe_comments (id, recipe_id, author, body, created_at)
		 VALUES (?, ?, ?, ?, ?)`
	).bind(
		crypto.randomUUID(),
		recipeId,
		author,
		body,
		new Date().toISOString()
	).run();
}

function buildEditedMarkdown(title: string, blocks: RecipeEditBlock[]): string {
	const parts = [`# ${title}`];
	for (const block of blocks) {
		if (
			['paragraph_title', 'doc_title'].includes(block.label) &&
			block.text.toLowerCase() !== title.toLowerCase()
		) {
			parts.push(`## ${block.text}`);
		} else if (block.label === 'abstract') {
			parts.push(`> ${block.text.replace(/\n/g, '\n> ')}`);
		} else {
			parts.push(block.text);
		}
	}
	return `${parts.join('\n\n')}\n`;
}

function buildEditedPreview(title: string, blocks: RecipeEditBlock[]): string {
	const texts = blocks
		.map((block) => block.text.trim())
		.filter((text) => text && text.toLowerCase() !== title.toLowerCase());
	return truncate(texts.join(' · '), 240);
}

function searchIndexStatements(
	env: Env,
	recipeId: string,
	title: string,
	body: string
) {
	return [
		env.DB.prepare('DELETE FROM recipes_fts WHERE recipe_id = ?').bind(recipeId),
		env.DB.prepare(
			'INSERT INTO recipes_fts (recipe_id, title, body) VALUES (?, ?, ?)'
		).bind(recipeId, title, body)
	];
}

export async function updateRecipe(
	env: Env,
	id: string,
	input: RecipeEditInput
): Promise<void> {
	const title = input.title.trim();
	if (!title) {
		throw new Error('Recipe title cannot be empty.');
	}
	const author = input.author.trim();
	if (!author) {
		throw new Error('Recipe author cannot be empty.');
	}
	if (author.length > 120) {
		throw new Error('Recipe author must be 120 characters or fewer.');
	}
	const editorName = input.editorName.trim();
	if (!editorName) {
		throw new Error('Please sign this edit with your name.');
	}
	if (editorName.length > 80) {
		throw new Error('Editor name must be 80 characters or fewer.');
	}
	const blocks = input.blocks
		.map((block) => ({
			...block,
			text: block.text.trim(),
			label: block.label.trim()
		}))
		.filter((block) => block.text.length > 0);
	if (blocks.length === 0) {
		throw new Error('A recipe needs at least one non-empty text block.');
	}

	const existing = await env.DB.prepare('SELECT id FROM recipes WHERE id = ?')
		.bind(id)
		.first<{ id: string }>();
	if (!existing) {
		throw new Error('Recipe not found.');
	}

	const now = new Date().toISOString();
	const markdown = buildEditedMarkdown(title, blocks);
	const preview = buildEditedPreview(title, blocks);
	const statements = [
		env.DB.prepare(
			`UPDATE recipes
			 SET title = ?, author = ?, markdown = ?, preview = ?, updated_at = ?
			 WHERE id = ?`
		).bind(title, author, markdown, preview, now, id),
		env.DB.prepare(
			`INSERT INTO recipe_edits (id, recipe_id, editor_name, edited_at)
			 VALUES (?, ?, ?, ?)`
		).bind(crypto.randomUUID(), id, editorName, now),
		env.DB.prepare('DELETE FROM recipe_blocks WHERE recipe_id = ?').bind(id),
		...blocks.map((block, index) =>
			env.DB.prepare(
				`INSERT INTO recipe_blocks (
					recipe_id, block_index, label, block_order, bbox_json, text
				) VALUES (?, ?, ?, ?, ?, ?)`
			).bind(id, index, block.label, block.order, JSON.stringify(block.box), block.text)
		),
		...searchIndexStatements(
			env,
			id,
			title,
			blocks.map((block) => block.text).join('\n')
		)
	];
	await env.DB.batch(statements);
}

export async function listJobs(
	env: Env
): Promise<UploadJobRecord[]> {
	const { results } = await env.DB.prepare(
		`SELECT id, filename, content_type, object_key, status, error, recipe_id,
			created_at, updated_at, claimed_at, completed_at
		 FROM upload_jobs
		 ORDER BY created_at DESC
		 LIMIT 200`
	).all<UploadJobRecord>();
	return results ?? [];
}

export async function getJobCounts(env: Env): Promise<JobCounts> {
	const { results } = await env.DB.prepare(
		'SELECT status, COUNT(*) AS count FROM upload_jobs GROUP BY status'
	).all<{ status: string; count: number }>();

	const counts: JobCounts = {
		total: 0,
		queued: 0,
		processing: 0,
		done: 0,
		failed: 0
	};
	for (const row of results ?? []) {
		const count = Number(row.count);
		counts.total += count;
		if (row.status in counts) {
			counts[row.status as keyof Omit<JobCounts, 'total'>] = count;
		}
	}
	return counts;
}

export async function createUploadJob(
	env: Env,
	file: File
): Promise<string> {
	const filename = sanitizeFilename(file.name || 'upload');
	const contentType = getAllowedUploadContentType(filename);
	if (!contentType) {
		throw new Error(
			`${filename} is not a supported file type. Upload JPG, PNG, HEIC, TIFF, WebP, BMP, or PDF.`
		);
	}
	if (file.size === 0) {
		throw new Error(`File is empty: ${filename}`);
	}
	if (file.size > MAX_UPLOAD_BYTES) {
		throw new Error(`${filename} is larger than the 50 MB upload limit.`);
	}

	const id = crypto.randomUUID();
	const objectKey = `originals/${id}/${filename}`;
	const now = new Date().toISOString();

	// Stream into R2 via FixedLengthStream when available in Workers so large
	// uploads do not buffer the entire file in Worker RAM.
	if (typeof FixedLengthStream === 'function') {
		const fixed = new FixedLengthStream(file.size);
		const pipePromise = file.stream().pipeTo(fixed.writable);
		await Promise.all([
			pipePromise,
			env.BUCKET.put(objectKey, fixed.readable, {
				httpMetadata: { contentType }
			})
		]);
	} else {
		await env.BUCKET.put(objectKey, await file.arrayBuffer(), {
			httpMetadata: { contentType }
		});
	}

	try {
		await env.DB.prepare(
			`INSERT INTO upload_jobs (
				id, filename, content_type, object_key, status, created_at, updated_at
			) VALUES (?, ?, ?, ?, 'queued', ?, ?)`
		).bind(id, filename, contentType, objectKey, now, now).run();
	} catch (error) {
		await env.BUCKET.delete(objectKey);
		throw error;
	}

	return id;
}

export async function claimNextJob(
	env: Env
): Promise<Pick<UploadJobRecord, 'id' | 'filename' | 'content_type' | 'object_key'> | null> {
	const staleCutoff = new Date(Date.now() - STALE_CLAIM_MS).toISOString();

	for (let attempt = 0; attempt < 5; attempt += 1) {
		const candidate = await env.DB.prepare(
			`SELECT id, filename, content_type, object_key
			 FROM upload_jobs
			 WHERE status = 'queued'
			    OR (status = 'processing' AND claimed_at IS NOT NULL AND claimed_at < ?)
			 ORDER BY created_at ASC, id ASC
			 LIMIT 1`
		)
			.bind(staleCutoff)
			.first<Pick<UploadJobRecord, 'id' | 'filename' | 'content_type' | 'object_key'>>();

		if (!candidate) return null;

		const now = new Date().toISOString();
		const result = await env.DB.prepare(
			`UPDATE upload_jobs
			 SET status = 'processing', claimed_at = ?, updated_at = ?
			 WHERE id = ?
			   AND (status = 'queued' OR (status = 'processing' AND claimed_at < ?))`
		)
			.bind(now, now, candidate.id, staleCutoff)
			.run();

		if ((result.meta.changes ?? 0) > 0) {
			return candidate;
		}
	}
	return null;
}

export async function getJobObject(
	env: Env,
	jobId: string
): Promise<{ filename: string; contentType: string; body: R2ObjectBody | null } | null> {
	const job = await env.DB.prepare(
		`SELECT filename, content_type, object_key
		 FROM upload_jobs
		 WHERE id = ?`
	).bind(jobId).first<{ filename: string; content_type: string; object_key: string }>();

	if (!job) return null;
	const object = await env.BUCKET.get(job.object_key);
	return {
		filename: job.filename,
		contentType: job.content_type,
		body: object
	};
}

function truncate(value: string, maxLength: number): string {
	const normalized = value.replace(/\s+/g, ' ').trim();
	return normalized.length > maxLength
		? `${normalized.slice(0, maxLength - 1)}…`
		: normalized;
}

function deriveTitle(
	page: WorkerPagePayload,
	filename: string
): string {
	const explicit = page.title?.trim();
	if (explicit) return truncate(explicit, 160);
	const titleBlock = page.blocks.find((block) =>
		['paragraph_title', 'doc_title'].includes(block.label ?? '')
	);
	if (titleBlock?.text?.trim()) return truncate(titleBlock.text, 160);
	const firstText = page.blocks.find((block) => block.text?.trim());
	if (firstText?.text) return truncate(firstText.text.split('\n')[0], 160);
	return filename.replace(/\.[^.]+$/, '') || 'Untitled recipe';
}

function derivePreview(page: WorkerPagePayload, title: string): string {
	const explicit = page.preview?.trim();
	if (explicit) return truncate(explicit, 240);
	const texts = page.blocks
		.map((block) => block.text?.trim() ?? '')
		.filter((text) => text && text !== title);
	return truncate(texts.join(' · '), 240);
}

function decodeBase64(encoded: string): Uint8Array {
	const binary = atob(encoded);
	const bytes = new Uint8Array(binary.length);
	for (let i = 0; i < binary.length; i += 1) {
		bytes[i] = binary.charCodeAt(i);
	}
	return bytes;
}

export async function completeJob(
	env: Env,
	jobId: string,
	pages: WorkerPagePayload[]
): Promise<string[]> {
	const job = await env.DB.prepare(
		`SELECT id, filename, object_key, status, recipe_id
		 FROM upload_jobs
		 WHERE id = ?`
	).bind(jobId).first<{
		id: string;
		filename: string;
		object_key: string;
		status: string;
		recipe_id: string | null;
	}>();

	if (!job) throw new Error(`Unknown upload job: ${jobId}`);
	if (job.status === 'done') {
		const { results } = await env.DB.prepare(
			`SELECT id FROM recipes WHERE original_key = ? ORDER BY source_page_number ASC, id ASC`
		).bind(job.object_key).all<{ id: string }>();
		const existingIds = (results ?? []).map((row) => row.id);
		if (existingIds.length > 0) return existingIds;
		return job.recipe_id ? [job.recipe_id] : [];
	}
	if (!Array.isArray(pages) || pages.length === 0) {
		throw new Error('OCR worker returned no pages.');
	}

	const recipeIds: string[] = [];
	const statements: D1PreparedStatement[] = [];
	const uploadedDisplayKeys: string[] = [];
	const now = new Date().toISOString();

	try {
		for (const [index, page] of pages.entries()) {
			const blocks = Array.isArray(page.blocks) ? page.blocks : [];
			const title = deriveTitle(page, job.filename);
			const preview = derivePreview(page, title);
			const recipeId = crypto.randomUUID();
			recipeIds.push(recipeId);

			let displayKey = '';
			if (page.display_image_base64) {
				displayKey = `display/${jobId}/${recipeId}.jpg`;
				await env.BUCKET.put(displayKey, decodeBase64(page.display_image_base64), {
					httpMetadata: { contentType: 'image/jpeg' }
				});
				uploadedDisplayKeys.push(displayKey);
			}

			statements.push(
				env.DB.prepare(
					`INSERT INTO recipes (
						id, title, source_filename, original_key, display_key, markdown, preview,
						source_page_number, source_page_count, created_at, updated_at
					) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)`
				).bind(
					recipeId,
					title,
					job.filename,
					job.object_key,
					displayKey,
					page.markdown ?? '',
					preview,
					page.page_number ?? index + 1,
					page.page_count ?? pages.length,
					now,
					now
				)
			);

			for (const [blockIndex, block] of blocks.entries()) {
				statements.push(
					env.DB.prepare(
						`INSERT INTO recipe_blocks (
							recipe_id, block_index, label, block_order, bbox_json, text
						) VALUES (?, ?, ?, ?, ?, ?)`
					).bind(
						recipeId,
						blockIndex,
						block.label ?? '',
						block.order ?? null,
						JSON.stringify(block.box ?? []),
						block.text ?? ''
					)
				);
			}

			statements.push(
				...searchIndexStatements(
					env,
					recipeId,
					title,
					blocks.map((block) => block.text ?? '').join('\n')
				)
			);
		}

		statements.push(
			env.DB.prepare(
				`UPDATE upload_jobs
				 SET status = 'done', error = NULL, recipe_id = ?,
					updated_at = ?, completed_at = ?
				 WHERE id = ?`
			).bind(recipeIds[0], now, now, jobId)
		);

		await env.DB.batch(statements);
	} catch (error) {
		await Promise.all(uploadedDisplayKeys.map((key) => env.BUCKET.delete(key)));
		throw error;
	}

	return recipeIds;
}

export async function failJob(
	env: Env,
	jobId: string,
	errorMessage: string
): Promise<void> {
	const now = new Date().toISOString();
	await env.DB.prepare(
		`UPDATE upload_jobs
		 SET status = 'failed', error = ?, updated_at = ?, completed_at = ?
		 WHERE id = ? AND status != 'done'`
	).bind(truncate(errorMessage || 'Unknown error', 4000), now, now, jobId).run();
}

export async function deleteRecipe(env: Env, id: string): Promise<boolean> {
	const existing = await env.DB.prepare(
		`SELECT id, original_key, display_key FROM recipes WHERE id = ?`
	).bind(id).first<{ id: string; original_key: string; display_key: string }>();

	if (!existing) return false;

	await env.DB.batch([
		env.DB.prepare('DELETE FROM recipes_fts WHERE recipe_id = ?').bind(id),
		env.DB.prepare('DELETE FROM recipe_blocks WHERE recipe_id = ?').bind(id),
		env.DB.prepare('DELETE FROM recipe_edits WHERE recipe_id = ?').bind(id),
		env.DB.prepare('DELETE FROM recipe_comments WHERE recipe_id = ?').bind(id),
		env.DB.prepare('UPDATE upload_jobs SET recipe_id = NULL WHERE recipe_id = ?').bind(id),
		env.DB.prepare('DELETE FROM recipes WHERE id = ?').bind(id)
	]);

	const keysToDelete: string[] = [];
	if (existing.display_key) {
		keysToDelete.push(existing.display_key);
	}
	if (existing.original_key) {
		const [otherRecipe, otherJob] = await Promise.all([
			env.DB.prepare('SELECT id FROM recipes WHERE original_key = ? LIMIT 1')
				.bind(existing.original_key)
				.first<{ id: string }>(),
			env.DB.prepare('SELECT id FROM upload_jobs WHERE object_key = ? LIMIT 1')
				.bind(existing.original_key)
				.first<{ id: string }>()
		]);
		if (!otherRecipe && !otherJob) {
			keysToDelete.push(existing.original_key);
		}
	}

	if (keysToDelete.length > 0) {
		await Promise.all(keysToDelete.map((key) => env.BUCKET.delete(key)));
	}

	return true;
}

export async function deleteRecipeComment(
	env: Env,
	recipeId: string,
	commentId: string
): Promise<boolean> {
	const result = await env.DB.prepare(
		`DELETE FROM recipe_comments WHERE id = ? AND recipe_id = ?`
	).bind(commentId, recipeId).run();
	return (result.meta.changes ?? 0) > 0;
}

export async function retryJob(env: Env, jobId: string): Promise<boolean> {
	const now = new Date().toISOString();
	const result = await env.DB.prepare(
		`UPDATE upload_jobs
		 SET status = 'queued', error = NULL, claimed_at = NULL, completed_at = NULL, updated_at = ?
		 WHERE id = ? AND status IN ('failed', 'processing')`
	).bind(now, jobId).run();
	return (result.meta.changes ?? 0) > 0;
}

export async function deleteJob(env: Env, jobId: string): Promise<boolean> {
	const existing = await env.DB.prepare(
		`SELECT id, object_key FROM upload_jobs WHERE id = ?`
	).bind(jobId).first<{ id: string; object_key: string }>();

	if (!existing) return false;

	await env.DB.prepare('DELETE FROM upload_jobs WHERE id = ?').bind(jobId).run();

	if (existing.object_key) {
		const [referencingRecipe, otherJob] = await Promise.all([
			env.DB.prepare('SELECT id FROM recipes WHERE original_key = ? LIMIT 1')
				.bind(existing.object_key)
				.first<{ id: string }>(),
			env.DB.prepare('SELECT id FROM upload_jobs WHERE object_key = ? LIMIT 1')
				.bind(existing.object_key)
				.first<{ id: string }>()
		]);
		if (!referencingRecipe && !otherJob) {
			await env.BUCKET.delete(existing.object_key);
		}
	}

	return true;
}

export interface AuthorCount {
	author: string;
	count: number;
}

export interface ManageOverview {
	recipeCount: number;
	commentCount: number;
	editCount: number;
	jobCounts: JobCounts;
	lastWorkerClaimAt: string | null;
	authors: AuthorCount[];
}

export async function getManageOverview(env: Env): Promise<ManageOverview> {
	const [recipeRow, commentRow, editRow, lastClaimRow, jobCounts, authorRows] = await Promise.all([
		env.DB.prepare('SELECT COUNT(*) AS count FROM recipes').first<{ count: number }>(),
		env.DB.prepare('SELECT COUNT(*) AS count FROM recipe_comments').first<{ count: number }>(),
		env.DB.prepare('SELECT COUNT(*) AS count FROM recipe_edits').first<{ count: number }>(),
		env.DB.prepare(
			'SELECT MAX(claimed_at) AS last_claimed_at FROM upload_jobs WHERE claimed_at IS NOT NULL'
		).first<{ last_claimed_at: string | null }>(),
		getJobCounts(env),
		env.DB.prepare(
			`SELECT author, COUNT(*) AS count
			 FROM recipes
			 GROUP BY author
			 ORDER BY count DESC, author ASC`
		).all<AuthorCount>()
	]);

	return {
		recipeCount: Number(recipeRow?.count ?? 0),
		commentCount: Number(commentRow?.count ?? 0),
		editCount: Number(editRow?.count ?? 0),
		jobCounts,
		lastWorkerClaimAt: lastClaimRow?.last_claimed_at ?? null,
		authors: (authorRows.results ?? []).map((row) => ({
			author: row.author,
			count: Number(row.count)
		}))
	};
}

export async function renameAuthor(
	env: Env,
	fromAuthorInput: string,
	toAuthorInput: string
): Promise<number> {
	const fromAuthor = fromAuthorInput.trim();
	const toAuthor = toAuthorInput.trim();
	if (!fromAuthor) {
		throw new Error('Choose an author to rename.');
	}
	if (!toAuthor) {
		throw new Error('New author name cannot be empty.');
	}
	if (toAuthor.length > 120) {
		throw new Error('Author name must be 120 characters or fewer.');
	}
	if (fromAuthor === toAuthor) {
		throw new Error('New author name must be different from the current name.');
	}

	const now = new Date().toISOString();
	const result = await env.DB.prepare(
		`UPDATE recipes SET author = ?, updated_at = ? WHERE author = ?`
	).bind(toAuthor, now, fromAuthor).run();
	return result.meta.changes ?? 0;
}

export async function exportPantryData(env: Env) {
	const [recipesRes, blocksRes, editsRes, commentsRes] = await Promise.all([
		env.DB.prepare(
			`SELECT id, title, author, source_filename, original_key, display_key, markdown, preview,
				source_page_number, source_page_count, created_at, updated_at
			 FROM recipes
			 ORDER BY created_at DESC, id ASC`
		).all<Record<string, unknown>>(),
		env.DB.prepare(
			`SELECT recipe_id, block_index, label, block_order, bbox_json, text
			 FROM recipe_blocks
			 ORDER BY recipe_id ASC, block_index ASC`
		).all<RecipeBlock & { recipe_id: string }>(),
		env.DB.prepare(
			`SELECT id, recipe_id, editor_name, edited_at
			 FROM recipe_edits
			 ORDER BY edited_at DESC, id DESC`
		).all<RecipeEditSignature & { recipe_id: string }>(),
		env.DB.prepare(
			`SELECT id, recipe_id, author, body, created_at
			 FROM recipe_comments
			 ORDER BY created_at ASC, id ASC`
		).all<RecipeComment & { recipe_id: string }>()
	]);

	const blocksByRecipe = new Map<string, RecipeBlock[]>();
	for (const { recipe_id, ...block } of blocksRes.results ?? []) {
		const list = blocksByRecipe.get(recipe_id) ?? [];
		list.push(block);
		blocksByRecipe.set(recipe_id, list);
	}

	const editsByRecipe = new Map<string, RecipeEditSignature[]>();
	for (const { recipe_id, ...edit } of editsRes.results ?? []) {
		const list = editsByRecipe.get(recipe_id) ?? [];
		list.push(edit);
		editsByRecipe.set(recipe_id, list);
	}

	const commentsByRecipe = new Map<string, RecipeComment[]>();
	for (const { recipe_id, ...comment } of commentsRes.results ?? []) {
		const list = commentsByRecipe.get(recipe_id) ?? [];
		list.push(comment);
		commentsByRecipe.set(recipe_id, list);
	}

	return {
		exported_at: new Date().toISOString(),
		recipes: (recipesRes.results ?? []).map((recipe) => {
			const id = String(recipe.id);
			return {
				...recipe,
				blocks: blocksByRecipe.get(id) ?? [],
				edits: editsByRecipe.get(id) ?? [],
				comments: commentsByRecipe.get(id) ?? []
			};
		})
	};
}

export async function checkDbHealth(env: Env): Promise<boolean> {
	const row = await env.DB.prepare('SELECT 1 AS ok').first<{ ok: number }>();
	return row?.ok === 1;
}
