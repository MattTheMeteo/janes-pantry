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

	function toEditable(
		block: { label: string; block_order: number | null; bbox_json: string; text: string }
	): EditableBlock {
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

	let title = $state(untrack(() => recipe.title));
	let blocks = $state<EditableBlock[]>(
		untrack(() => recipe.blocks.map(toEditable))
	);

	$effect(() => {
		const failure = form as
			| { error?: string; title?: string; blocks?: EditableBlock[] }
			| null
			| undefined;
		if (failure && Array.isArray(failure.blocks)) {
			title = failure.title ?? title;
			blocks = failure.blocks.map((block) => ({ ...block }));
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
</script>

<svelte:head>
	<title>Edit {recipe.title} · Jane's Pantry</title>
</svelte:head>

<div class="edit-page">
	<div class="top-row">
		<a class="back-link" href={`/recipes/${recipe.id}`}>← Back to recipe</a>
		<span class="muted">Proofreading mode</span>
	</div>

	<div class="edit-layout">
		<aside class="image-panel card">
			<img
				src={recipe.has_original ? `/api/recipes/${recipe.id}/image` : '/sample-card.jpg'}
				alt={`Original recipe card for ${recipe.title}`}
			/>
			<p class="muted image-hint">Compare against the original while correcting the text.</p>
		</aside>

		<form class="editor card" method="POST">
			<div class="eyebrow">Proofread recipe</div>
			<h1 class="serif">Edit recipe</h1>

			{#if form?.error}
				<div class="notice" role="alert">{form.error}</div>
			{/if}

			<label class="title-field">
				<span>Recipe title</span>
				<input name="title" bind:value={title} required />
			</label>

			<div class="blocks-head">
				<div>
					<h2 class="serif">Text blocks</h2>
					<p class="muted">Leave a block empty to remove it when saving.</p>
				</div>
				<button class="btn secondary small" type="button" onclick={addBlock}>+ Add block</button>
			</div>

			<div class="blocks">
				{#each blocks as block, index (`${block.label}-${block.order}-${index}`)}
					<div class="block-editor">
						<div class="block-top">
							<span class="block-label">{block.label || `block ${index + 1}`}</span>
							<button
								class="remove"
								type="button"
								title="Remove block"
								aria-label={`Remove block ${index + 1}`}
								onclick={() => removeBlock(index)}
							>
								×
							</button>
						</div>
						<input type="hidden" name="label" value={block.label} />
						<input type="hidden" name="order" value={block.order ?? ''} />
						<input type="hidden" name="box" value={JSON.stringify(block.box)} />
						<textarea name="text" bind:value={block.text} rows={rowsFor(block.text)}></textarea>
					</div>
				{/each}
			</div>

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
		color: var(--muted);
		font-size: 13px;
		text-decoration: none;
	}

	.back-link:hover {
		color: var(--ink);
	}

	.edit-layout {
		display: grid;
		grid-template-columns: minmax(280px, 0.8fr) minmax(0, 1.2fr);
		gap: 26px;
		align-items: start;
	}

	.image-panel {
		position: sticky;
		top: 98px;
		padding: 12px;
	}

	.image-panel img {
		display: block;
		width: 100%;
		max-height: 68vh;
		object-fit: contain;
		border-radius: 7px;
		background: #e9e3d8;
	}

	.image-hint {
		margin: 10px 4px 2px;
		font-size: 11px;
	}

	.editor {
		padding: 28px 30px 30px;
		display: grid;
		gap: 18px;
	}

	.editor h1 {
		font-size: 38px;
		font-weight: 500;
		letter-spacing: -0.03em;
		margin: -8px 0 0;
	}

	.title-field {
		display: grid;
		gap: 7px;
		font-size: 12px;
		font-weight: 700;
		color: var(--muted);
		text-transform: uppercase;
		letter-spacing: 0.08em;
	}

	.title-field input {
		font-family: 'Iowan Old Style', Georgia, serif;
		font-size: 22px;
		font-weight: 600;
		color: var(--ink);
		background: #fffdf8;
		border: 1px solid rgba(88, 66, 34, 0.22);
		border-radius: 9px;
		padding: 10px 12px;
		outline: none;
		text-transform: none;
		letter-spacing: 0;
	}

	.title-field input:focus,
	.block-editor textarea:focus {
		border-color: var(--accent);
		box-shadow: 0 0 0 3px rgba(200, 90, 53, 0.12);
	}

	.blocks-head {
		display: flex;
		align-items: end;
		justify-content: space-between;
		gap: 14px;
		padding-top: 4px;
	}

	.blocks-head h2 {
		font-size: 23px;
		font-weight: 600;
		margin: 0 0 4px;
	}

	.blocks-head p {
		margin: 0;
		font-size: 12px;
	}

	.blocks {
		display: grid;
		gap: 12px;
	}

	.block-editor {
		padding: 11px 12px 12px;
		border: 1px solid rgba(88, 66, 34, 0.15);
		border-radius: 11px;
		background: rgba(245, 239, 226, 0.44);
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
		font-size: 10px;
		text-transform: uppercase;
		letter-spacing: 0.09em;
		font-weight: 700;
		color: #958774;
	}

	.remove {
		border: 0;
		background: transparent;
		color: #a9927b;
		font-size: 20px;
		line-height: 1;
		padding: 0 3px;
	}

	.remove:hover {
		color: var(--red);
	}

	.block-editor textarea {
		width: 100%;
		resize: vertical;
		font-family: 'Iowan Old Style', 'Palatino Linotype', Palatino, Georgia, serif;
		font-size: 17px;
		line-height: 1.5;
		color: #3e382e;
		background: #fffdf8;
		border: 1px solid rgba(88, 66, 34, 0.17);
		border-radius: 8px;
		padding: 9px 10px;
		outline: none;
	}

	.editor-foot {
		display: flex;
		justify-content: flex-end;
		gap: 10px;
		padding-top: 8px;
		border-top: 1px solid rgba(88, 66, 34, 0.1);
	}

	@media (max-width: 900px) {
		.edit-layout {
			grid-template-columns: 1fr;
		}

		.image-panel {
			position: static;
		}

		.editor {
			padding: 22px 18px 24px;
		}
	}
</style>
