<script lang="ts">
	import { untrack } from 'svelte';
	import { enhance } from '$app/forms';
	import { isHiddenChromeBlock } from '#lib/recipes';
	import type { PageProps } from './$types';

	const NAME_STORAGE_KEY = 'janes_pantry_family_name';
	const LEGACY_OCR_MAX_EDGE = 3000;
	const LEGACY_DISPLAY_MAX_EDGE = 1800;

	interface EditableBlock {
		id: number;
		label: string;
		order: number | null;
		box: number[];
		text: string;
	}

	let { data, form }: PageProps = $props();
	let recipe = $derived(data.recipe);

	let nextBlockId = 1;

	function toEditableBlocks(source: typeof recipe): EditableBlock[] {
		return source.blocks.map((block) => {
			let box: number[] = [];
			try {
				const parsed = JSON.parse(block.bbox_json);
				if (Array.isArray(parsed)) box = parsed as number[];
			} catch {
				box = [];
			}
			return {
				id: nextBlockId++,
				label: block.label,
				order: block.block_order,
				box,
				text: block.text
			};
		});
	}

	function toEditableBlocksFromForm(
		sourceBlocks: Array<{ label: string; order: number | null; box: number[]; text: string }>
	): EditableBlock[] {
		return sourceBlocks.map((block) => ({
			id: nextBlockId++,
			label: block.label,
			order: block.order,
			box: block.box,
			text: block.text
		}));
	}

	function initialBlocks(): EditableBlock[] {
		if (form?.blocks) {
			return toEditableBlocksFromForm(form.blocks);
		}
		return toEditableBlocks(data.recipe);
	}

	let title = $state(untrack(() => form?.title ?? data.recipe.title));
	let author = $state(untrack(() => form?.author ?? data.recipe.author));
	let mealType = $state(untrack(() => form?.mealType ?? data.recipe.meal_type));
	let recipeBox = $state(untrack(() => form?.box ?? data.recipe.box));
	let editorName = $state(untrack(() => form?.editorName ?? data.defaultUserName ?? ''));
	let blocks = $state<EditableBlock[]>(untrack(() => initialBlocks()));
	let saving = $state(false);
	let deleting = $state(false);
	let confirmDelete = $state(false);
	let activeBox = $state<number[] | null>(null);
	let imgNaturalWidth = $state(0);
	let imgNaturalHeight = $state(0);

	let syncedRecipeId = untrack(() => data.recipe.id);
	let syncedForm: typeof form = untrack(() => form);

	$effect(() => {
		const recipeId = data.recipe.id;
		const currentForm = form;
		if (recipeId === syncedRecipeId && currentForm === syncedForm) return;

		const recipeChanged = recipeId !== syncedRecipeId;
		syncedRecipeId = recipeId;
		syncedForm = currentForm;

		if (currentForm && 'blocks' in currentForm && currentForm.blocks) {
			title = currentForm.title ?? data.recipe.title;
			author = currentForm.author ?? data.recipe.author;
			mealType = currentForm.mealType ?? data.recipe.meal_type;
			recipeBox = currentForm.box ?? data.recipe.box;
			editorName = currentForm.editorName ?? data.defaultUserName ?? '';
			blocks = toEditableBlocksFromForm(currentForm.blocks);
		} else if (recipeChanged) {
			title = data.recipe.title;
			author = data.recipe.author;
			mealType = data.recipe.meal_type;
			recipeBox = data.recipe.box;
			editorName = data.defaultUserName ?? '';
			blocks = toEditableBlocks(data.recipe);
		}
	});

	$effect(() => {
		// Reset per-recipe ephemeral state when navigating between recipes.
		void data.recipe.id;
		confirmDelete = false;
		activeBox = null;
	});

	$effect(() => {
		if (untrack(() => editorName)) return;
		try {
			const saved = localStorage.getItem(NAME_STORAGE_KEY);
			if (saved) {
				editorName = saved;
			}
		} catch {
			// Ignore storage errors.
		}
	});

	let imageSrc = $derived(
		recipe.has_original ? `/api/recipes/${recipe.id}/image` : '/sample-card.jpg'
	);

	let bboxCoordScale = $derived.by(() => {
		if (!imgNaturalWidth || !imgNaturalHeight) return 1;
		let maxRatio = 1;
		for (const block of blocks) {
			if (block.box.length < 4) continue;
			const [, , x2, y2] = block.box;
			maxRatio = Math.max(maxRatio, x2 / imgNaturalWidth, y2 / imgNaturalHeight);
		}
		if (maxRatio <= 1.02) return 1;
		const longEdge = Math.max(imgNaturalWidth, imgNaturalHeight);
		// Legacy PDF/HEIC uploads ran OCR at up to 3000px while display JPEGs were
		// downscaled to 1800px; recover that ratio when boxes exceed the display image.
		if (longEdge === LEGACY_DISPLAY_MAX_EDGE) {
			return Math.max(LEGACY_OCR_MAX_EDGE / LEGACY_DISPLAY_MAX_EDGE, maxRatio);
		}
		return maxRatio;
	});

	let highlightStyle = $derived.by(() => {
		if (!activeBox || activeBox.length < 4 || !imgNaturalWidth || !imgNaturalHeight) {
			return null;
		}
		const [x1, y1, x2, y2] = activeBox;
		if (x2 <= x1 || y2 <= y1) return null;
		const coordWidth = imgNaturalWidth * bboxCoordScale;
		const coordHeight = imgNaturalHeight * bboxCoordScale;
		const left = Math.max(0, Math.min(100, (x1 / coordWidth) * 100));
		const top = Math.max(0, Math.min(100, (y1 / coordHeight) * 100));
		const right = Math.max(left, Math.min(100, (x2 / coordWidth) * 100));
		const bottom = Math.max(top, Math.min(100, (y2 / coordHeight) * 100));
		if (right <= left || bottom <= top) return null;
		return {
			left: `${left}%`,
			top: `${top}%`,
			width: `${right - left}%`,
			height: `${bottom - top}%`
		};
	});

	function trackImageDimensions(node: HTMLImageElement, source: string) {
		void source;
		imgNaturalWidth = 0;
		imgNaturalHeight = 0;

		const update = () => {
			imgNaturalWidth = node.naturalWidth;
			imgNaturalHeight = node.naturalHeight;
		};

		if (node.complete && node.naturalWidth > 0) {
			update();
			return;
		}

		node.addEventListener('load', update);
		return () => {
			node.removeEventListener('load', update);
		};
	}

	function addBlock() {
		blocks = [...blocks, { id: nextBlockId++, label: 'text', order: null, box: [], text: '' }];
	}

	function removeBlock(id: number) {
		blocks = blocks.filter((block) => block.id !== id);
	}

	function rowsFor(text: string): number {
		return Math.max(2, Math.min(12, text.split('\n').length + 1));
	}

	function labelName(label: string): string {
		if (label === 'paragraph_title' || label === 'doc_title') return 'Heading';
		if (label === 'abstract') return 'Note';
		if (label === 'header') return 'Header';
		if (label === 'footer') return 'Footer';
		if (label === 'number') return 'Page number';
		if (label === 'header_image' || label === 'footer_image') return 'Image';
		return 'Text';
	}
</script>

<svelte:head>
	<title>Edit {recipe.title} · Jane's Pantry</title>
</svelte:head>

<div class="edit-page">
	<div class="top-row">
		<a class="back-link" href={`/recipes/${recipe.id}`}>Back to recipe</a>
		<a class="back-link" href="/">Recipe box</a>
	</div>

	<div class="edit-heading">
		<h1>Proofread this recipe</h1>
		<p>
			Compare the text with the card, fix anything the reader misread, and sign your edit. Focusing
			a block highlights its region on the card.
		</p>
	</div>

	<div class="edit-layout">
		<aside class="image-panel">
			<div class="image-stage">
				<img
					src={imageSrc}
					alt={`Original recipe card for ${recipe.title}`}
					{@attach (node) => trackImageDimensions(node as HTMLImageElement, imageSrc)}
				/>
				{#if highlightStyle}
					<div
						class="bbox-highlight"
						aria-hidden="true"
						style:left={highlightStyle.left}
						style:top={highlightStyle.top}
						style:width={highlightStyle.width}
						style:height={highlightStyle.height}
					></div>
				{/if}
			</div>
		</aside>

		<form
			class="editor"
			method="POST"
			action="?/save"
			{@attach enhance(() => {
				saving = true;
				try {
					if (editorName.trim()) {
						localStorage.setItem(NAME_STORAGE_KEY, editorName.trim());
					}
				} catch {
					// Ignore storage errors.
				}
				return async ({ update }) => {
					saving = false;
					await update({ reset: false });
				};
			})}
		>
			{#if form?.error}
				<div class="notice" role="alert">{form.error}</div>
			{/if}

			<input type="hidden" name="expectedUpdatedAt" value={data.recipe.updated_at} />

			<div class="meta-fields">
				<label class="title-field">
					<span>Recipe title</span>
					<input name="title" bind:value={title} required maxlength="160" />
				</label>
				<label class="title-field">
					<span>Recipe author</span>
					<input
						name="author"
						bind:value={author}
						required
						maxlength="120"
						placeholder="e.g. Jane Moore"
					/>
				</label>
			</div>

			<div class="category-fields">
				<label class="meta-select-field">
					<span>Recipe box</span>
					<select name="recipeBox" bind:value={recipeBox}>
						<option value="">Not assigned</option>
						<option value="brown">Brown box</option>
						<option value="green">Green box</option>
					</select>
				</label>
				<label class="meta-select-field">
					<span>Meal type</span>
					<input
						name="mealType"
						bind:value={mealType}
						list="meal-type-options"
						maxlength="80"
						placeholder="e.g. Appetizers, Desserts"
					/>
					{#if data.mealTypes.length > 0}
						<datalist id="meal-type-options">
							{#each data.mealTypes as option (option)}
								<option value={option}></option>
							{/each}
						</datalist>
					{/if}
				</label>
			</div>

			<div class="blocks-head">
				<div>
					<h2>Text blocks</h2>
					<p>
						Leave a block empty to remove it when you save. Blocks marked "Hidden on card" are
						preserved unless you remove them.
					</p>
				</div>
				<button class="btn secondary small" type="button" onclick={addBlock}>Add block</button>
			</div>

			<div class="blocks">
				{#each blocks as block, index (block.id)}
					<div class="block-editor">
						<div class="block-top">
							<div class="block-meta">
								<span class="block-label">{labelName(block.label)}</span>
								{#if isHiddenChromeBlock(block.label)}
									<span
										class="block-tag"
										title="Usually hidden on the recipe card. It stays saved unless you remove it or clear its text."
									>
										Hidden on card
									</span>
								{/if}
							</div>
							<button
								class="remove"
								type="button"
								title="Remove block"
								aria-label={`Remove block ${index + 1}`}
								onclick={() => removeBlock(block.id)}
							>
								Remove
							</button>
						</div>
						<input type="hidden" name="label" value={block.label} />
						<input type="hidden" name="order" value={block.order ?? ''} />
						<input type="hidden" name="box" value={JSON.stringify(block.box)} />
						<textarea
							name="text"
							aria-label={`${labelName(block.label)} block ${index + 1}`}
							bind:value={block.text}
							rows={rowsFor(block.text)}
							onfocus={() => (activeBox = block.box.length >= 4 ? block.box : null)}
							onblur={() => (activeBox = null)}
						></textarea>
					</div>
				{/each}
			</div>

			<label class="signature-field">
				<span>Sign this edit</span>
				<input
					name="editorName"
					bind:value={editorName}
					required
					maxlength="80"
					autocomplete="name"
					placeholder="Enter your name"
				/>
				<small>Your name and today's date are saved with this edit.</small>
			</label>

			<div class="editor-foot">
				<a class="btn secondary" href={`/recipes/${recipe.id}`}>Cancel</a>
				<button class="btn" type="submit" disabled={saving}>
					{saving ? 'Saving…' : 'Save changes'}
				</button>
			</div>
		</form>
	</div>

	{#if data.user?.isAdmin}
		<section class="danger-zone" aria-labelledby="danger-zone-title">
			<div>
				<h2 id="danger-zone-title">Delete this recipe</h2>
				<p>
					Permanently remove this recipe, its edit history, and its comments from the recipe box.
				</p>
			</div>
			{#if confirmDelete}
				<div class="danger-confirm">
					<button
						class="btn secondary small"
						type="button"
						disabled={deleting}
						onclick={() => (confirmDelete = false)}
					>
						Cancel
					</button>
					<form
						method="POST"
						action="?/delete"
						{@attach enhance(() => {
							deleting = true;
							return async ({ update }) => {
								deleting = false;
								await update();
							};
						})}
					>
						<button class="btn danger small" type="submit" disabled={deleting}>
							{deleting ? 'Deleting…' : 'Yes, delete recipe'}
						</button>
					</form>
				</div>
			{:else}
				<button class="remove" type="button" onclick={() => (confirmDelete = true)}>
					Delete recipe
				</button>
			{/if}
		</section>
	{/if}
</div>

<style>
	.edit-page {
		display: grid;
		gap: 18px;
	}

	.top-row {
		display: flex;
		justify-content: space-between;
		align-items: center;
		gap: 14px;
	}

	.back-link {
		display: inline-flex;
		align-items: center;
		min-height: 40px;
		color: var(--muted);
		font-size: 13px;
		text-decoration: none;
		border-bottom: 1px solid transparent;
	}

	.back-link:hover {
		color: var(--violet);
		border-bottom-color: var(--violet);
	}

	.edit-heading h1 {
		font-family: var(--display);
		font-size: clamp(34px, 4.5vw, 52px);
		font-weight: 500;
		letter-spacing: -0.035em;
		line-height: 1;
		margin: 12px 0 8px;
	}

	.edit-heading p {
		margin: 0;
		color: var(--muted);
		font-size: 14px;
	}

	.edit-layout {
		display: grid;
		grid-template-columns: minmax(260px, 0.78fr) minmax(0, 1.22fr);
		gap: 30px;
		align-items: start;
	}

	.image-panel {
		position: sticky;
		top: 98px;
		padding: 12px;
		background: var(--card);
		border: 1px solid var(--line-strong);
		border-radius: 3px;
	}

	.image-stage {
		position: relative;
		width: fit-content;
		max-width: 100%;
		margin: 0 auto;
		overflow: hidden;
	}

	.image-stage img {
		display: block;
		max-width: 100%;
		max-height: 68vh;
		width: auto;
		height: auto;
		background: var(--lilac-soft);
		border: 1px solid rgba(68, 42, 98, 0.12);
	}

	.bbox-highlight {
		position: absolute;
		border: 2.5px solid var(--violet);
		background: rgba(132, 91, 184, 0.18);
		border-radius: 2px;
		pointer-events: none;
		box-shadow: 0 0 0 2px rgba(255, 251, 254, 0.75);
	}

	.editor {
		padding: 26px 28px 28px;
		display: grid;
		gap: 18px;
		background: var(--card);
		border: 1px solid var(--line-strong);
		border-top: 4px solid var(--violet);
		border-radius: 3px;
	}

	.meta-fields {
		display: grid;
		grid-template-columns: minmax(0, 1.35fr) minmax(180px, 0.65fr);
		gap: 14px;
	}

	.category-fields {
		display: grid;
		grid-template-columns: minmax(160px, 0.45fr) minmax(0, 1fr);
		gap: 14px;
	}

	.meta-select-field {
		display: grid;
		gap: 6px;
		min-width: 0;
		font-size: 12px;
		font-weight: 700;
		color: var(--muted);
	}

	.meta-select-field select,
	.meta-select-field input {
		min-width: 0;
		font-family: 'Karla', ui-sans-serif, system-ui, sans-serif;
		font-size: 15px;
		color: var(--ink);
		background: #faf5ff;
		border: 1px solid rgba(110, 72, 161, 0.28);
		border-radius: 3px;
		padding: 9px 10px;
	}

	.meta-select-field select:focus,
	.meta-select-field input:focus {
		border-color: var(--violet);
	}

	.title-field {
		display: grid;
		gap: 7px;
		min-width: 0;
		font-size: 12px;
		font-weight: 700;
		color: var(--muted);
	}

	.title-field input {
		min-width: 0;
		font-family: var(--display);
		font-size: 24px;
		font-weight: 500;
		color: var(--ink);
		background: #faf5ff;
		border: 1px solid rgba(110, 72, 161, 0.28);
		border-radius: 3px;
		padding: 10px 12px;
	}

	.signature-field {
		display: grid;
		gap: 6px;
		padding: 13px 14px;
		background: #f8f1ff;
		border: 1px solid rgba(110, 72, 161, 0.2);
		border-left: 4px solid var(--violet);
		border-radius: 3px;
		font-size: 12px;
		font-weight: 700;
		color: var(--muted);
	}

	.signature-field input {
		font-family: 'Karla', ui-sans-serif, system-ui, sans-serif;
		font-size: 16px;
		font-weight: 400;
		color: var(--ink);
		background: var(--card);
		border: 1px solid rgba(110, 72, 161, 0.28);
		border-radius: 3px;
		padding: 9px 10px;
	}

	.signature-field small {
		font-size: 12px;
		font-weight: 400;
		color: var(--muted);
	}

	.title-field input:focus,
	.signature-field input:focus,
	.block-editor textarea:focus {
		border-color: var(--violet);
	}

	.blocks-head {
		display: flex;
		align-items: end;
		justify-content: space-between;
		gap: 14px;
		padding-top: 16px;
		border-top: 1px solid var(--line);
	}

	.blocks-head h2 {
		font-family: var(--display);
		font-size: 24px;
		font-weight: 500;
		margin: 0 0 3px;
	}

	.blocks-head p {
		margin: 0;
		font-size: 12px;
		color: var(--muted);
	}

	.blocks {
		display: grid;
		gap: 12px;
	}

	.block-editor {
		padding: 11px 12px 12px;
		border: 1px solid rgba(110, 72, 161, 0.2);
		background: #fbf6ff;
		border-radius: 3px;
		display: grid;
		gap: 7px;
	}

	.block-top {
		display: flex;
		justify-content: space-between;
		align-items: center;
		gap: 10px;
	}

	.block-meta {
		display: flex;
		align-items: center;
		gap: 8px;
		flex-wrap: wrap;
	}

	.block-label {
		font-size: 12px;
		font-weight: 700;
		color: var(--muted);
	}

	.block-tag {
		font-size: 10px;
		font-weight: 700;
		letter-spacing: 0.06em;
		text-transform: uppercase;
		color: var(--muted);
		background: #f3ebff;
		border: 1px solid rgba(110, 72, 161, 0.2);
		border-radius: 999px;
		padding: 2px 7px;
	}

	.remove {
		min-height: 40px;
		border: 1px solid rgba(156, 62, 79, 0.35);
		border-radius: 3px;
		background: transparent;
		color: var(--red);
		font-size: 12px;
		font-weight: 700;
		padding: 6px 10px;
		cursor: pointer;
	}

	.remove:hover {
		background: var(--red-soft);
		border-color: var(--red);
	}

	.block-editor textarea {
		width: 100%;
		resize: vertical;
		font-family: 'Karla', ui-sans-serif, system-ui, sans-serif;
		font-size: 16px;
		line-height: 1.6;
		color: var(--ink);
		background: var(--card);
		border: 1px solid rgba(110, 72, 161, 0.22);
		border-radius: 3px;
		padding: 9px 10px;
	}

	.editor-foot {
		display: flex;
		justify-content: flex-end;
		gap: 10px;
		padding-top: 14px;
		border-top: 1px solid var(--line);
	}

	.danger-zone {
		margin-top: 10px;
		padding: 18px 20px;
		background: var(--card);
		border: 1px solid rgba(156, 62, 79, 0.3);
		border-left: 4px solid var(--red);
		border-radius: 3px;
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 18px;
		flex-wrap: wrap;
	}

	.danger-zone h2 {
		font-family: var(--display);
		font-size: 20px;
		font-weight: 500;
		margin: 0 0 3px;
		color: var(--red);
	}

	.danger-zone p {
		margin: 0;
		font-size: 13px;
		color: var(--muted);
	}

	.danger-confirm {
		display: flex;
		align-items: center;
		gap: 8px;
	}

	.btn.danger {
		background: var(--red);
		border-color: var(--red);
		color: #fff;
	}

	@media (max-width: 900px) {
		.edit-layout {
			grid-template-columns: 1fr;
		}

		.image-panel {
			position: static;
		}

		.editor {
			padding: 20px 16px 22px;
		}
	}

	@media (max-width: 600px) {
		.meta-fields,
		.category-fields {
			grid-template-columns: 1fr;
		}
	}
</style>
