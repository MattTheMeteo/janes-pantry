<script lang="ts">
	import { untrack } from 'svelte';
	import type { PageProps } from './$types';

	let { data, form }: PageProps = $props();
	let recipe = $derived(data.recipe);
	let edits = $derived(data.edits);
	let comments = $derived(data.comments);
	let commentAuthor = $state(untrack(() => form?.commentAuthor ?? ''));
	let commentBody = $state(untrack(() => form?.commentBody ?? ''));

	$effect(() => {
		const failure = form as
			| { error?: string; commentAuthor?: string; commentBody?: string }
			| null
			| undefined;
		if (failure?.error) {
			const failedAuthor = failure.commentAuthor;
			const failedBody = failure.commentBody;
			untrack(() => {
				commentAuthor = failedAuthor ?? commentAuthor;
				commentBody = failedBody ?? commentBody;
			});
		}
	});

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

	const MONTHS = [
		'Jan',
		'Feb',
		'Mar',
		'Apr',
		'May',
		'Jun',
		'Jul',
		'Aug',
		'Sep',
		'Oct',
		'Nov',
		'Dec'
	];

	function dateLabel(value: string): string {
		const [year, month, day] = value.slice(0, 10).split('-');
		const monthIndex = Number(month) - 1;
		if (!year || !day || !Number.isInteger(monthIndex) || !MONTHS[monthIndex]) {
			return value.slice(0, 10);
		}
		return `${MONTHS[monthIndex]} ${Number(day)}, ${year}`;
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
	{#if data.commented}
		<div class="saved-notice" role="status">Comment added.</div>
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
						: `Added ${dateLabel(recipe.created_at)}`}
				</span>
			</figcaption>
		</figure>

		<article class="paper-panel">
			<h1>{recipe.title}</h1>
			<p class="byline">
				Recipe by <strong>{recipe.author}</strong>
				{#if edits.length > 0}
					<span class="byline-dot" aria-hidden="true">·</span>
					Last edited by <strong>{edits[0].editor_name}</strong> on {dateLabel(
						edits[0].edited_at
					)}
				{/if}
			</p>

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

			{#if edits.length > 1}
				<details class="edit-history">
					<summary>Edit history ({edits.length})</summary>
					<ol>
						{#each edits as edit (edit.id)}
							<li>
								<strong>{edit.editor_name}</strong>
								<span>{dateLabel(edit.edited_at)}</span>
							</li>
						{/each}
					</ol>
				</details>
			{/if}
		</article>
	</div>

	<section id="comments" class="comments-section" aria-labelledby="comments-title">
		<div class="comments-heading">
			<h2 id="comments-title">Comments</h2>
			<p>
				{comments.length === 0
					? 'No comments yet.'
					: `${comments.length} comment${comments.length === 1 ? '' : 's'}`}
			</p>
		</div>

		<div class="comments-layout">
			<div class="comments-list">
				{#if comments.length === 0}
					<div class="comments-empty">
						<p>No notes yet. Leave the first comment for this recipe.</p>
					</div>
				{:else}
					<ol class="comment-list">
						{#each comments as comment (comment.id)}
							<li class="comment-card">
								<div class="comment-meta">
									<strong>{comment.author}</strong>
									<span>{dateLabel(comment.created_at)}</span>
								</div>
								<p>{comment.body}</p>
							</li>
						{/each}
					</ol>
				{/if}
			</div>

			<form class="comment-form" method="POST">
				{#if form?.error}
					<div class="notice" role="alert">{form.error}</div>
				{/if}
				<h3>Leave a comment</h3>
				<label class="comment-field">
					<span>Your name</span>
					<input
						name="commentAuthor"
						bind:value={commentAuthor}
						required
						maxlength="80"
						autocomplete="name"
						placeholder="Your name"
					/>
				</label>
				<label class="comment-field">
					<span>Comment</span>
					<textarea
						name="commentBody"
						bind:value={commentBody}
						required
						maxlength="2000"
						rows="4"
						placeholder="Share a note about this recipe"
					></textarea>
				</label>
				<button class="btn" type="submit">Post comment</button>
			</form>
		</div>
	</section>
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
		margin: 0 0 10px;
	}

	.byline {
		margin: 0 0 24px;
		color: var(--muted);
		font-size: 13px;
		line-height: 1.5;
	}

	.byline strong {
		color: var(--ink-soft);
		font-weight: 700;
	}

	.byline-dot {
		margin: 0 4px;
		color: var(--line-strong);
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

	.edit-history {
		margin-top: 24px;
		padding-top: 14px;
		border-top: 1px solid var(--line);
		font-size: 13px;
		color: var(--muted);
	}

	.edit-history summary {
		cursor: pointer;
		font-weight: 700;
		color: var(--plum);
		min-height: 32px;
		display: flex;
		align-items: center;
	}

	.edit-history ol {
		margin: 8px 0 0;
		padding-left: 18px;
		display: grid;
		gap: 6px;
	}

	.edit-history li {
		line-height: 1.5;
	}

	.edit-history li span {
		margin-left: 8px;
		color: var(--muted);
	}

	.comments-section {
		margin-top: 26px;
		display: grid;
		gap: 18px;
	}

	.comments-heading {
		display: flex;
		align-items: baseline;
		justify-content: space-between;
		gap: 16px;
		padding-bottom: 12px;
		border-bottom: 1px solid var(--line-strong);
	}

	.comments-heading h2 {
		font-family: var(--display);
		font-size: 32px;
		font-weight: 500;
		letter-spacing: -0.02em;
		margin: 0;
	}

	.comments-heading p {
		margin: 0;
		color: var(--muted);
		font-size: 13px;
	}

	.comments-layout {
		display: grid;
		grid-template-columns: minmax(0, 1.1fr) minmax(280px, 0.9fr);
		gap: 24px;
		align-items: start;
	}

	.comments-empty {
		padding: 28px 22px;
		background: var(--card);
		border: 1px dashed var(--line-strong);
		border-radius: 3px;
		color: var(--muted);
		font-size: 14px;
	}

	.comments-empty p {
		margin: 0;
	}

	.comment-list {
		list-style: none;
		margin: 0;
		padding: 0;
		display: grid;
		gap: 12px;
	}

	.comment-card {
		padding: 14px 16px;
		background: var(--card);
		border: 1px solid var(--line-strong);
		border-left: 4px solid var(--petal);
		border-radius: 3px;
	}

	.comment-meta {
		display: flex;
		justify-content: space-between;
		align-items: baseline;
		gap: 12px;
		margin-bottom: 6px;
		font-size: 12px;
		color: var(--muted);
	}

	.comment-meta strong {
		color: var(--ink);
		font-size: 13px;
	}

	.comment-card p {
		margin: 0;
		color: #3a2a4a;
		font-size: 15px;
		line-height: 1.6;
		white-space: pre-line;
		overflow-wrap: anywhere;
	}

	.comment-form {
		display: grid;
		gap: 14px;
		padding: 20px 21px 22px;
		background: var(--card);
		border: 1px solid var(--line-strong);
		border-top: 4px solid var(--violet);
		border-radius: 3px;
	}

	.comment-form h3 {
		font-family: var(--display);
		font-size: 23px;
		font-weight: 500;
		margin: 0;
	}

	.comment-field {
		display: grid;
		gap: 6px;
		font-size: 12px;
		font-weight: 700;
		color: var(--muted);
	}

	.comment-field input,
	.comment-field textarea {
		width: 100%;
		font-family: 'Karla', ui-sans-serif, system-ui, sans-serif;
		font-size: 16px;
		font-weight: 400;
		color: var(--ink);
		background: #faf5ff;
		border: 1px solid rgba(110, 72, 161, 0.28);
		border-radius: 3px;
		padding: 9px 10px;
	}

	.comment-field textarea {
		resize: vertical;
		line-height: 1.5;
	}

	.comment-field input:focus,
	.comment-field textarea:focus {
		border-color: var(--violet);
	}

	.comment-field input:focus-visible,
	.comment-field textarea:focus-visible {
		outline: 3px solid var(--violet-bright);
		outline-offset: 2px;
	}

	.comment-form .btn {
		justify-self: start;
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

	@media (max-width: 800px) {
		.comments-heading {
			align-items: start;
			flex-direction: column;
			gap: 4px;
		}

		.comments-layout {
			grid-template-columns: 1fr;
		}
	}
</style>
