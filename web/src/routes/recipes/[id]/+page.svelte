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
				index !== titleIndex &&
				!['header', 'footer', 'number', 'header_image', 'footer_image'].includes(block.label)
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
		<a class="back-link" href="/">Back to the recipe box</a>
		<div class="actions">
			<a class="btn small" href={`/recipes/${recipe.id}/edit`}>Edit recipe</a>
			{#if recipe.markdown}
				<a class="btn secondary small" href={`/api/recipes/${recipe.id}/markdown`}>Download Markdown</a>
			{/if}
		</div>
	</div>

	{#if data.saved}
		<div class="saved-notice" role="status">Changes saved to the recipe box.</div>
	{/if}

	<div class="recipe-layout">
		<figure class="image-panel">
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

		<article class="paper-panel">
			<h1>{recipe.title}</h1>

			{#if visibleBlocks.length === 0}
				<p class="muted">No recipe text was saved for this card yet.</p>
			{:else}
				<div class="blocks">
					{#each visibleBlocks as block (block.block_index)}
						{#if ['paragraph_title', 'doc_title'].includes(block.label)}
							<h2 class="block-title">{block.text}</h2>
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
		gap: 18px;
	}

	.back-row {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 14px;
		flex-wrap: wrap;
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

	.actions {
		display: flex;
		gap: 8px;
		flex-wrap: wrap;
	}

	.saved-notice {
		padding: 12px 15px;
		border-left: 4px solid var(--leaf);
		background: var(--green-soft);
		color: #2d5a41;
		font-size: 13px;
	}

	.recipe-layout {
		display: grid;
		grid-template-columns: minmax(0, 0.95fr) minmax(0, 1.05fr);
		gap: 30px;
		align-items: start;
	}

	.image-panel {
		margin: 0;
		padding: 13px;
		background: var(--card);
		border: 1px solid var(--line-strong);
		border-radius: 3px;
		position: sticky;
		top: 98px;
	}

	.image-panel img {
		display: block;
		width: 100%;
		max-height: 68vh;
		object-fit: contain;
		border: 1px solid rgba(68, 42, 98, 0.12);
		background: var(--lilac-soft);
	}

	.image-panel figcaption {
		display: flex;
		justify-content: space-between;
		gap: 12px;
		padding: 11px 3px 2px;
		color: var(--muted);
		font-size: 12px;
	}

	.image-panel figcaption span:first-child {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.paper-panel {
		position: relative;
		padding: 34px 34px 38px 46px;
		background: var(--card);
		border: 1px solid var(--line-strong);
		border-top: 4px solid var(--violet);
		border-radius: 3px;
		box-shadow: 7px 7px 0 var(--lilac);
	}

	.paper-panel::before {
		content: '';
		position: absolute;
		top: 0;
		bottom: 0;
		left: 25px;
		width: 1px;
		background: rgba(214, 169, 207, 0.7);
	}

	.paper-panel h1 {
		font-family: var(--display);
		font-size: clamp(36px, 4.4vw, 52px);
		font-weight: 500;
		letter-spacing: -0.03em;
		line-height: 1.02;
		margin: 0 0 24px;
	}

	.blocks {
		display: grid;
		gap: 17px;
	}

	.block-title {
		font-family: var(--display);
		font-size: 25px;
		font-weight: 500;
		letter-spacing: -0.015em;
		margin: 10px 0 0;
	}

	.block-text {
		margin: 0;
		font-size: 18px;
		line-height: 1.72;
		white-space: pre-line;
		color: #3a2a4a;
		max-width: 62ch;
	}

	.block-text.note {
		padding: 12px 15px;
		border-left: 3px solid var(--petal);
		background: #fbf4fc;
		font-size: 16px;
	}

	@media (max-width: 900px) {
		.recipe-layout {
			grid-template-columns: 1fr;
		}

		.image-panel {
			position: static;
		}

		.paper-panel {
			padding: 26px 20px 30px 36px;
		}

		.paper-panel::before {
			left: 18px;
		}
	}
</style>
