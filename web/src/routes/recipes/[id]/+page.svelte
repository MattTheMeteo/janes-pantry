<script lang="ts">
	import { untrack } from 'svelte';
	import { enhance } from '$app/forms';
	import { filterVisibleBlocks, formatDate } from '#lib/recipes';
	import type { PageProps } from './$types';

	const NAME_STORAGE_KEY = 'janes_pantry_family_name';

	let { data, form }: PageProps = $props();
	let recipe = $derived(data.recipe);
	let edits = $derived(data.edits);
	let comments = $derived(data.comments);
	let siblings = $derived(data.siblings);
	let visibleBlocks = $derived(filterVisibleBlocks(recipe.blocks, recipe.title));

	let currentSiblingIndex = $derived(siblings.findIndex((item) => item.id === recipe.id));
	let prevPage = $derived(currentSiblingIndex > 0 ? siblings[currentSiblingIndex - 1] : null);
	let nextPage = $derived(
		currentSiblingIndex >= 0 && currentSiblingIndex < siblings.length - 1
			? siblings[currentSiblingIndex + 1]
			: null
	);

	let commentAuthor = $state('');
	let commentBody = $state('');
	let postingComment = $state(false);
	let checkedBlocks = $state<Record<number, boolean>>({});
	let lightboxOpen = $state(false);
	let rotation = $state(0);
	let wakeLockActive = $state(false);
	let wakeLockSupported = $state(false);
	let wakeLockSentinel: WakeLockSentinel | null = null;

	$effect(() => {
		// Reset per-recipe ephemeral state when navigating between recipes.
		void recipe.id;
		checkedBlocks = {};
		lightboxOpen = false;
		rotation = 0;
	});

	$effect(() => {
		wakeLockSupported = typeof navigator !== 'undefined' && 'wakeLock' in navigator;
		return () => {
			void releaseWakeLock();
		};
	});

	$effect(() => {
		const defaultName = data.defaultUserName;
		if (untrack(() => commentAuthor)) return;
		try {
			const saved = localStorage.getItem(NAME_STORAGE_KEY);
			commentAuthor = saved || defaultName || '';
		} catch {
			if (defaultName) {
				commentAuthor = defaultName;
			}
		}
	});

	async function toggleWakeLock() {
		if (wakeLockActive) {
			await releaseWakeLock();
			return;
		}
		try {
			wakeLockSentinel = await navigator.wakeLock.request('screen');
			wakeLockActive = true;
			wakeLockSentinel.addEventListener('release', () => {
				wakeLockActive = false;
				wakeLockSentinel = null;
			});
		} catch {
			wakeLockActive = false;
		}
	}

	async function releaseWakeLock() {
		if (wakeLockSentinel) {
			try {
				await wakeLockSentinel.release();
			} catch {
				// Ignore release errors when tab is already hidden.
			}
			wakeLockSentinel = null;
		}
		wakeLockActive = false;
	}

	function toggleBlock(blockIndex: number) {
		checkedBlocks = {
			...checkedBlocks,
			[blockIndex]: !checkedBlocks[blockIndex]
		};
	}

	function rememberName(name: string) {
		const trimmed = name.trim();
		if (!trimmed) return;
		try {
			localStorage.setItem(NAME_STORAGE_KEY, trimmed);
		} catch {
			// Ignore storage quota / privacy mode errors.
		}
	}

	function onKeydown(event: KeyboardEvent) {
		if (event.key === 'Escape' && lightboxOpen) {
			lightboxOpen = false;
		}
	}
</script>

<svelte:window onkeydown={onKeydown} />

<svelte:head>
	<title>{recipe.title} · Jane's Pantry</title>
</svelte:head>

<div class="recipe-page">
	<div class="back-row no-print">
		<a class="back-link" href="/">Back to the recipe box</a>
		<div class="actions">
			{#if wakeLockSupported}
				<button
					class={{ btn: true, secondary: !wakeLockActive, small: true }}
					type="button"
					aria-pressed={wakeLockActive}
					onclick={toggleWakeLock}
				>
					{wakeLockActive ? 'Screen awake ✓' : 'Keep screen awake'}
				</button>
			{/if}
			<button class="btn secondary small" type="button" onclick={() => window.print()}>
				Print card
			</button>
			{#if data.user}
				<a class="btn small" href={`/recipes/${recipe.id}/edit`}>Edit recipe</a>
			{/if}
			{#if recipe.markdown}
				<a class="btn secondary small" href={`/api/recipes/${recipe.id}/markdown`}>
					Download Markdown
				</a>
			{/if}
		</div>
	</div>

	{#if data.saved}
		<div class="saved-notice no-print" role="status">Changes saved to the recipe box.</div>
	{/if}
	{#if data.commented}
		<div class="saved-notice no-print" role="status">Comment added.</div>
	{/if}

	{#if siblings.length > 1}
		<nav class="sibling-nav no-print" aria-label="Recipe pages">
			<span>Page {recipe.source_page_number} of {recipe.source_page_count}</span>
			<div class="sibling-links">
				{#if prevPage}
					<a class="btn secondary small" href={`/recipes/${prevPage.id}`}>
						← Page {prevPage.source_page_number}
					</a>
				{/if}
				{#if nextPage}
					<a class="btn secondary small" href={`/recipes/${nextPage.id}`}>
						Page {nextPage.source_page_number} →
					</a>
				{/if}
			</div>
		</nav>
	{/if}

	<div class="recipe-layout">
		<figure class="image-panel no-print">
			<button
				class="image-trigger"
				type="button"
				onclick={() => (lightboxOpen = true)}
				aria-label="Inspect original recipe card full size"
			>
				<img
					src={recipe.has_original ? `/api/recipes/${recipe.id}/image` : '/sample-card.jpg'}
					alt={`Original recipe card for ${recipe.title}`}
				/>
				<span class="zoom-hint">Click to zoom & rotate</span>
			</button>
			<figcaption>
				<span>{recipe.source_filename}</span>
				<span>
					{recipe.source_page_count > 1
						? `Page ${recipe.source_page_number} of ${recipe.source_page_count}`
						: `Added ${formatDate(recipe.created_at)}`}
				</span>
			</figcaption>
		</figure>

		<article class="paper-panel">
			<h1>{recipe.title}</h1>
			<p class="byline">
				Recipe by <strong>{recipe.author}</strong>
				{#if edits.length > 0}
					<span class="byline-dot" aria-hidden="true">·</span>
					Last edited by <strong>{edits[0].editor_name}</strong> on {formatDate(
						edits[0].edited_at
					)}
				{/if}
			</p>

			{#if visibleBlocks.length === 0}
				<p class="muted">No recipe text was saved for this card yet.</p>
			{:else}
				<p class="cook-hint no-print">Tip: tap any line while cooking to check it off.</p>
				<div class="blocks">
					{#each visibleBlocks as block (block.block_index)}
						{#if ['paragraph_title', 'doc_title'].includes(block.label)}
							<h2 class="block-title">{block.text}</h2>
						{:else if block.label === 'abstract'}
							<p class="block-text note">{block.text}</p>
						{:else}
							<button
								type="button"
								class={{ 'block-text': true, 'block-checkable': true, checked: !!checkedBlocks[block.block_index] }}
								aria-pressed={!!checkedBlocks[block.block_index]}
								onclick={() => toggleBlock(block.block_index)}
							>
								<span class="check-box no-print" aria-hidden="true">
									{checkedBlocks[block.block_index] ? '✓' : ''}
								</span>
								<span>{block.text}</span>
							</button>
						{/if}
					{/each}
				</div>
			{/if}

			{#if edits.length > 1}
				<details class="edit-history no-print">
					<summary>Edit history ({edits.length})</summary>
					<ol>
						{#each edits as edit (edit.id)}
							<li>
								<strong>{edit.editor_name}</strong>
								<span>{formatDate(edit.edited_at)}</span>
							</li>
						{/each}
					</ol>
				</details>
			{/if}
		</article>
	</div>

	<section id="comments" class="comments-section no-print" aria-labelledby="comments-title">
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
									<div class="comment-meta-right">
										<span>{formatDate(comment.created_at)}</span>
										{#if data.user}
											<form
												method="POST"
												action="?/deleteComment"
												{@attach enhance(() => {
													return async ({ update }) => {
														await update();
													};
												})}
											>
												<input type="hidden" name="commentId" value={comment.id} />
												<button
													class="comment-delete"
													type="submit"
													aria-label={`Delete comment by ${comment.author}`}
												>
													Delete
												</button>
											</form>
										{/if}
									</div>
								</div>
								<p>{comment.body}</p>
							</li>
						{/each}
					</ol>
				{/if}
			</div>

			{#if data.user}
				<form
					class="comment-form"
					method="POST"
					action="?/comment"
					{@attach enhance(() => {
						postingComment = true;
						rememberName(commentAuthor);
						return async ({ result, update }) => {
							postingComment = false;
							if (result.type === 'redirect') {
								commentBody = '';
							}
							await update({ reset: false });
						};
					})}
				>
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
					<button class="btn" type="submit" disabled={postingComment}>
						{postingComment ? 'Posting…' : 'Post comment'}
					</button>
				</form>
			{:else}
				<div class="comment-signin">
					<h3>Family notes</h3>
					<p>Sign in with a family email to leave a comment or proofread this recipe.</p>
					<a
						class="btn secondary small"
						href={`/login?next=${encodeURIComponent(`/recipes/${recipe.id}`)}`}
					>
						Family sign in
					</a>
				</div>
			{/if}
		</div>
	</section>
</div>

{#if lightboxOpen}
	<div
		class="lightbox no-print"
		role="dialog"
		aria-modal="true"
		aria-label={`Original recipe card for ${recipe.title}`}
	>
		<div class="lightbox-bar">
			<span>{recipe.source_filename}</span>
			<div class="lightbox-controls">
				<button
					class="btn secondary small"
					type="button"
					onclick={() => (rotation = (rotation + 90) % 360)}
				>
					Rotate 90°
				</button>
				<button class="btn small" type="button" onclick={() => (lightboxOpen = false)}>
					Close
				</button>
			</div>
		</div>
		<div class="lightbox-stage">
			<img
				src={recipe.has_original ? `/api/recipes/${recipe.id}/image` : '/sample-card.jpg'}
				alt={`Original recipe card for ${recipe.title}`}
				style:transform={`rotate(${rotation}deg)`}
			/>
		</div>
	</div>
{/if}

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

	.sibling-nav {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 12px;
		padding: 10px 14px;
		background: var(--card);
		border: 1px solid var(--line-strong);
		border-radius: 3px;
		font-size: 13px;
		color: var(--muted);
	}

	.sibling-links {
		display: flex;
		gap: 8px;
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

	.image-trigger {
		position: relative;
		display: block;
		width: 100%;
		padding: 0;
		border: 0;
		background: transparent;
		cursor: zoom-in;
	}

	.image-panel img {
		display: block;
		width: 100%;
		max-height: 68vh;
		object-fit: contain;
		border: 1px solid rgba(68, 42, 98, 0.12);
		background: var(--lilac-soft);
	}

	.zoom-hint {
		position: absolute;
		right: 10px;
		bottom: 10px;
		padding: 4px 8px;
		border-radius: 3px;
		background: rgba(43, 27, 63, 0.78);
		color: #fff9ff;
		font-size: 11px;
		font-weight: 700;
		opacity: 0;
		transition: opacity 0.15s ease;
	}

	.image-trigger:hover .zoom-hint,
	.image-trigger:focus-visible .zoom-hint {
		opacity: 1;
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
		margin: 0 0 16px;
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

	.cook-hint {
		margin: 0 0 14px;
		font-size: 12px;
		color: var(--muted);
	}

	.blocks {
		display: grid;
		gap: 14px;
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

	.block-checkable {
		display: flex;
		align-items: flex-start;
		gap: 11px;
		width: 100%;
		padding: 4px 6px;
		margin: -4px -6px;
		border: 0;
		border-radius: 4px;
		background: transparent;
		text-align: left;
		cursor: pointer;
		transition: background 0.12s ease, opacity 0.12s ease;
	}

	.block-checkable:hover {
		background: #faf3ff;
	}

	.check-box {
		flex: 0 0 auto;
		width: 20px;
		height: 20px;
		margin-top: 6px;
		border: 1.5px solid var(--line-strong);
		border-radius: 3px;
		display: grid;
		place-items: center;
		font-size: 13px;
		font-weight: 700;
		color: var(--green);
		background: var(--card);
	}

	.block-checkable.checked {
		opacity: 0.55;
		text-decoration: line-through;
	}

	.block-checkable.checked .check-box {
		background: var(--green-soft);
		border-color: var(--green);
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

	.comment-meta-right {
		display: flex;
		align-items: center;
		gap: 10px;
	}

	.comment-delete {
		border: 0;
		background: transparent;
		color: var(--red);
		font-size: 12px;
		font-weight: 700;
		padding: 2px 4px;
		cursor: pointer;
		text-decoration: underline;
	}

	.comment-delete:hover {
		opacity: 0.78;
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

	.comment-form .btn {
		justify-self: start;
	}

	.comment-signin {
		display: grid;
		gap: 10px;
		padding: 20px 21px 22px;
		background: var(--card);
		border: 1px solid var(--line-strong);
		border-top: 4px solid var(--lilac);
		border-radius: 3px;
	}

	.comment-signin h3 {
		font-family: var(--display);
		font-size: 23px;
		font-weight: 500;
		margin: 0;
	}

	.comment-signin p {
		margin: 0;
		color: var(--muted);
		font-size: 14px;
		line-height: 1.55;
	}

	.comment-signin .btn {
		justify-self: start;
	}

	.lightbox {
		position: fixed;
		inset: 0;
		z-index: 100;
		background: rgba(24, 12, 38, 0.92);
		display: grid;
		grid-template-rows: auto 1fr;
		padding: 18px;
		gap: 14px;
	}

	.lightbox-bar {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 12px;
		color: #f4eefb;
		font-size: 14px;
	}

	.lightbox-controls {
		display: flex;
		gap: 8px;
	}

	.lightbox-stage {
		display: grid;
		place-items: center;
		overflow: auto;
	}

	.lightbox-stage img {
		max-width: 92vw;
		max-height: 82vh;
		object-fit: contain;
		border-radius: 3px;
		transition: transform 0.2s ease;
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

	@media print {
		.recipe-layout {
			display: block;
		}

		.paper-panel {
			box-shadow: none;
			border: 1px solid #999;
			padding: 18px 22px;
		}

		.paper-panel::before {
			display: none;
		}

		.block-checkable.checked {
			opacity: 1;
			text-decoration: none;
		}
	}
</style>
