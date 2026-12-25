<script lang="ts">
	import { untrack } from 'svelte';
	import type { PageProps } from './$types';

	interface EditableBlock {
		label: string;
		order: number | null;
		box: number[];
		text: string;
	}

	let { data, form }: PageProps = $props();
	let recipe = $derived(data.recipe);

	function toEditable(block: {
		label: string;
		block_order: number | null;
		bbox_json: string;
		text: string;
	}): EditableBlock {
		let box: number[] = [];
		try {
			const parsed = JSON.parse(block.bbox_json);
			if (Array.isArray(parsed)) box = parsed as number[];
		} catch {
			box = [];
		}
		return {
			label: block.label,
			order: block.block_order,
			box,
			text: block.text
		};
	}

	function editableBlocks(source: typeof recipe): EditableBlock[] {
		const blocks = source.blocks
			.map(toEditable)
			.filter((block) => block.text.trim().length > 0);
		const titleIndex = blocks.findIndex(
			(block) => block.text.trim().toLowerCase() === source.title.trim().toLowerCase()
		);
		return blocks.filter(
			(block, index) =>
				index !== titleIndex &&
				!['header', 'footer', 'number', 'header_image', 'footer_image'].includes(block.label)
		);
	}

	let activeRecipeId = untrack(() => recipe.id);
	let title = $state(untrack(() => recipe.title));
	let author = $state(untrack(() => recipe.author));
	let editorName = $state('');
	let blocks = $state<EditableBlock[]>(untrack(() => editableBlocks(recipe)));

	$effect(() => {
		const id = recipe.id;
		const failure = form as
			| {
					error?: string;
					title?: string;
					author?: string;
					editorName?: string;
					blocks?: EditableBlock[];
			  }
			| null
			| undefined;

		if (id !== activeRecipeId) {
			activeRecipeId = id;
			untrack(() => {
				title = recipe.title;
				author = recipe.author;
				editorName = '';
				blocks = editableBlocks(recipe);
			});
			return;
		}

		if (failure && Array.isArray(failure.blocks)) {
			const failedTitle = failure.title;
			const failedAuthor = failure.author;
			const failedEditorName = failure.editorName;
			const failedBlocks = failure.blocks;
			untrack(() => {
				title = failedTitle ?? title;
				author = failedAuthor ?? author;
				editorName = failedEditorName ?? editorName;
				blocks = failedBlocks.map((block) => ({ ...block }));
			});
		}
	});

	function addBlock() {
		blocks = [...blocks, { label: 'text', order: null, box: [], text: '' }];
	}

	function removeBlock(index: number) {
		blocks = blocks.filter((_, current) => current !== index);
	}

	function rowsFor(text: string): number {
		return Math.max(2, Math.min(12, text.split('\n').length + 1));
	}

	function labelName(label: string): string {
		if (label === 'paragraph_title' || label === 'doc_title') return 'Heading';
		if (label === 'abstract') return 'Note';
		if (label === 'header') return 'Header';
		if (label === 'footer') return 'Footer';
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
		<p>Compare the text with the card, fix anything the reader misread, and sign your edit.</p>
	</div>

	<div class="edit-layout">
		<aside class="image-panel">
			<img
				src={recipe.has_original ? `/api/recipes/${recipe.id}/image` : '/sample-card.jpg'}
				alt={`Original recipe card for ${recipe.title}`}
			/>
		</aside>

		<form class="editor" method="POST">
			{#if form?.error}
				<div class="notice" role="alert">{form.error}</div>
			{/if}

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

			<div class="blocks-head">
				<div>
					<h2>Text blocks</h2>
					<p>Leave a block empty to remove it when you save.</p>
				</div>
				<button class="btn secondary small" type="button" onclick={addBlock}>Add block</button>
			</div>

			<div class="blocks">
				{#each blocks as block, index (`${block.label}-${block.order}-${index}`)}
					<div class="block-editor">
						<div class="block-top">
							<span class="block-label">{labelName(block.label)}</span>
							<button
								class="remove"
								type="button"
								title="Remove block"
								aria-label={`Remove block ${index + 1}`}
								onclick={() => removeBlock(index)}
							>
								Remove
							</button>
						</div>
						<input type="hidden" name="label" value={block.label} />
						<input type="hidden" name="order" value={block.order ?? ''} />
						<input type="hidden" name="box" value={JSON.stringify(block.box)} />
						<textarea name="text" bind:value={block.text} rows={rowsFor(block.text)}></textarea>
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
				<button class="btn" type="submit">Save changes</button>
			</div>
		</form>
	</div>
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

	.image-panel img {
		display: block;
		width: 100%;
		max-height: 68vh;
		object-fit: contain;
		background: var(--lilac-soft);
		border: 1px solid rgba(68, 42, 98, 0.12);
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

	.title-field input:focus-visible,
	.signature-field input:focus-visible,
	.block-editor textarea:focus-visible {
		outline: 3px solid var(--violet-bright);
		outline-offset: 2px;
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

	.block-label {
		font-size: 12px;
		font-weight: 700;
		color: var(--muted);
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
		.meta-fields {
			grid-template-columns: 1fr;
		}
	}
</style>
