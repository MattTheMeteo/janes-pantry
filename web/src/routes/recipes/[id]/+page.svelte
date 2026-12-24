<script lang="ts">
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	let recipe = $derived(data.recipe);

	let visibleBlocks = $derived.by(() => {
		const blocks = recipe.blocks.filter((block) => block.text.trim().length > 0);
		const titleIndex = blocks.findIndex(
			(block) => block.text.trim().toLowerCase() === recipe.title.trim().toLowerCase()
		);
		return blocks.filter(
			(block, index) =>
				index !== titleIndex && !['header', 'footer', 'number', 'header_image', 'footer_image'].includes(block.label)
		);
	});

	function when(value: string): string {
		return value.slice(0, 10);
	}
</script>

<svelte:head>
	<title>{recipe.title} · Jane's Pantry</title>
</svelte:head>

<div class="recipe-page">
	<div class="back-row">
		<a class="back-link" href="/">← Back to recipe box</a>
		<div class="actions">
			<a class="btn small" href={`/recipes/${recipe.id}/edit`}>Edit / proofread</a>
			{#if recipe.markdown}
				<a class="btn secondary small" href={`/api/recipes/${recipe.id}/markdown`}>Download Markdown</a>
			{/if}
		</div>
	</div>

	{#if data.saved}
		<div class="saved-notice" role="status">Changes saved to the recipe box.</div>
	{/if}

	<div class="recipe-layout">
		<figure class="image-panel card">
			<img
				src={recipe.has_original ? `/api/recipes/${recipe.id}/image` : '/sample-card.jpg'}
				alt={`Original recipe card for ${recipe.title}`}
			/>
			<figcaption>
				<span>{recipe.source_filename}</span>
				<span>
					{recipe.source_page_count > 1
						? `Page ${recipe.source_page_number} of ${recipe.source_page_count}`
						: `Added ${when(recipe.created_at)}`}
				</span>
			</figcaption>
		</figure>

		<article class="paper-panel card">
			<div class="eyebrow">From the recipe box</div>
			<h1 class="serif">{recipe.title}</h1>

			{#if visibleBlocks.length === 0}
				<p class="muted">No OCR text blocks were saved for this recipe.</p>
			{:else}
				<div class="blocks">
					{#each visibleBlocks as block (block.block_index)}
						{#if ['paragraph_title', 'doc_title'].includes(block.label)}
							<h2 class="serif block-title">{block.text}</h2>
						{:else if block.label === 'abstract'}
							<p class="block-text note">{block.text}</p>
						{:else}
							<p class="block-text">{block.text}</p>
						{/if}
					{/each}
				</div>
			{/if}
		</article>
	</div>
</div>

<style>
	.recipe-page {
		display: grid;
		gap: 20px;
	}

	.back-row {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 12px;
	}

	.back-row .actions {
		display: flex;
		gap: 8px;
		flex-wrap: wrap;
		justify-content: flex-end;
	}

	.saved-notice {
		padding: 12px 15px;
		border-radius: 11px;
		background: var(--green-soft);
		border: 1px solid rgba(53, 115, 80, 0.18);
		color: #2d5d40;
		font-size: 13px;
	}

	.back-link {
		color: var(--muted);
		font-size: 13px;
		text-decoration: none;
	}

	.back-link:hover {
		color: var(--ink);
	}

	.recipe-layout {
		display: grid;
		grid-template-columns: minmax(0, 0.95fr) minmax(0, 1.05fr);
		gap: 28px;
		align-items: start;
	}

	.image-panel {
		margin: 0;
		padding: 14px;
		position: sticky;
		top: 98px;
	}

	.image-panel img {
		display: block;
		width: 100%;
		max-height: 70vh;
		object-fit: contain;
		border-radius: 7px;
		background: #e9e3d8;
	}

	.image-panel figcaption {
		display: flex;
		justify-content: space-between;
		gap: 12px;
		padding: 11px 4px 2px;
		color: var(--muted);
		font-size: 11px;
	}

	.image-panel figcaption span:first-child {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.paper-panel {
		padding: 34px 36px 38px;
		background:
			linear-gradient(90deg, rgba(200, 90, 53, 0.16) 0 2px, transparent 2px) 34px 0 / 1px 100% no-repeat,
			rgba(255, 253, 248, 0.92);
	}

	h1 {
		font-size: clamp(36px, 4.5vw, 52px);
		font-weight: 500;
		letter-spacing: -0.03em;
		line-height: 1.02;
		margin: 14px 0 24px;
	}

	.blocks {
		display: grid;
		gap: 16px;
	}

	.block-title {
		font-size: 25px;
		font-weight: 600;
		letter-spacing: -0.015em;
		margin: 12px 0 0;
	}

	.block-text {
		margin: 0;
		font-family: 'Iowan Old Style', 'Palatino Linotype', Palatino, Georgia, serif;
		font-size: 18px;
		line-height: 1.62;
		white-space: pre-line;
		color: #3e382e;
	}

	.block-text.note {
		padding: 14px 16px;
		border-left: 3px solid rgba(200, 90, 53, 0.45);
		background: rgba(245, 239, 226, 0.7);
		border-radius: 0 9px 9px 0;
	}

	@media (max-width: 900px) {
		.recipe-layout {
			grid-template-columns: 1fr;
		}

		.image-panel {
			position: static;
		}

		.paper-panel {
			padding: 26px 22px 30px;
		}
	}
</style>
