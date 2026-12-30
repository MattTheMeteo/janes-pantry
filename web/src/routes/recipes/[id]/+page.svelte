<script lang="ts">
	import { untrack } from 'svelte';
	import { enhance } from '$app/forms';
	import { filterVisibleBlocks, formatDate, formatRecipeBox } from '#lib/recipes';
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
	let confirmDeleteCommentId = $state<string | null>(null);
	let postingComment = $state(false);
	let checkedBlocks = $state<Record<number, boolean>>({});
	let lightboxOpen = $state(false);
	let lightboxDialog: HTMLDialogElement | null = $state(null);
	let lightboxTrigger: HTMLButtonElement | null = $state(null);
	let rotation = $state(0);
	let wakeLockActive = $state(false);
	let wakeLockEnabled = $state(false);
	let wakeLockSupported = $state(false);
	let wakeLockSentinel: WakeLockSentinel | null = null;

	let formFields = $derived(
		form && typeof form === 'object' ? (form as Record<string, unknown>) : null
	);
	let formError = $derived(typeof formFields?.error === 'string' ? formFields.error : '');
	let formCommentError = $derived(
		typeof formFields?.commentError === 'string' ? formFields.commentError : ''
	);
	let formCommentAuthor = $derived(
		typeof formFields?.commentAuthor === 'string' ? formFields.commentAuthor : null
	);
	let formCommentBody = $derived(
		typeof formFields?.commentBody === 'string' ? formFields.commentBody : null
	);

	$effect(() => {
		// Reset per-recipe ephemeral state when navigating between recipes.
		void recipe.id;
		checkedBlocks = {};
		lightboxOpen = false;
		rotation = 0;
		commentBody = '';
		confirmDeleteCommentId = null;
	});

	$effect(() => {
		wakeLockSupported = typeof navigator !== 'undefined' && 'wakeLock' in navigator;
		return () => {
			wakeLockEnabled = false;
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

	$effect(() => {
		// Restore a failed comment submission, work with or without JS.
		if (formCommentAuthor !== null) {
			commentAuthor = formCommentAuthor;
		}
		if (formCommentBody !== null) {
			commentBody = formCommentBody;
		}
	});

	async function acquireWakeLock() {
		if (!wakeLockSupported) return;
		try {
			const sentinel = await navigator.wakeLock.request('screen');
			if (!wakeLockEnabled) {
				await sentinel.release();
				return;
			}
			wakeLockSentinel = sentinel;
			wakeLockActive = true;
			sentinel.addEventListener('release', () => {
				if (wakeLockSentinel === sentinel) {
					wakeLockSentinel = null;
					wakeLockActive = false;
				}
			});
		} catch {
			wakeLockActive = false;
		}
	}

	async function toggleWakeLock() {
		if (wakeLockEnabled) {
			wakeLockEnabled = false;
			await releaseWakeLock();
			return;
		}
		wakeLockEnabled = true;
		await acquireWakeLock();
	}

	async function releaseWakeLock() {
		const sentinel = wakeLockSentinel;
		wakeLockSentinel = null;
		if (sentinel) {
			try {
				await sentinel.release();
			} catch {
				// Ignore release errors when tab is already hidden.
			}
		}
		wakeLockActive = false;
	}

	async function handleVisibilityChange() {
		if (document.visibilityState === 'visible' && wakeLockEnabled && !wakeLockActive) {
			await acquireWakeLock();
		}
	}

	function openLightbox() {
		lightboxOpen = true;
	}

	function closeLightbox() {
		lightboxOpen = false;
	}

	function onLightboxClick(event: MouseEvent) {
		if (event.target === lightboxDialog) {
			closeLightbox();
		}
	}

	$effect(() => {
		const dialog = lightboxDialog;
		if (!dialog) return;
		if (lightboxOpen) {
			if (!dialog.open) {
				dialog.showModal();
				dialog.querySelector<HTMLButtonElement>('.lightbox-close')?.focus();
			}
		} else if (dialog.open) {
			dialog.close();
		}
	});

	$effect(() => {
		if (!lightboxOpen) return;
		const previousOverflow = document.body.style.overflow;
		document.body.style.overflow = 'hidden';
		return () => {
			document.body.style.overflow = previousOverflow;
			const trigger = lightboxTrigger;
			if (trigger?.isConnected) {
				trigger.focus();
			}
		};
	});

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
</script>

<svelte:document onvisibilitychange={handleVisibilityChange} />

<svelte:head>
	<title>{recipe.title} · Jane's Pantry</title>
</svelte:head>

<div class="recipe-page">
	<div class="back-row no-print">
		<a class="back-link" href="/">Back to the recipe box</a>
		<div class="actions">
			{#if wakeLockSupported}
				<button
					class={{ btn: true, secondary: !wakeLockEnabled, small: true }}
					type="button"
					aria-pressed={wakeLockEnabled}
					onclick={toggleWakeLock}
				>
					{wakeLockEnabled ? 'Screen awake ✓' : 'Keep screen awake'}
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
				bind:this={lightboxTrigger}
				onclick={openLightbox}
				aria-label="Inspect original recipe card full size"
			>
				<img
					src={recipe.has_original ? `/api/recipes/${recipe.id}/image` : '/sample-card.jpg'}
					alt={`Original recipe card for ${recipe.title}`}
				/>
				<span class="zoom-hint">Click to zoom & rotate</span>
			</button>
			<figcaption>
				{#if data.user && recipe.source_filename}
					<span class="source-name">{recipe.source_filename}</span>
				{/if}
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
				{#if data.user && edits.length > 0}
					<span class="byline-dot" aria-hidden="true">·</span>
					Last edited by <strong>{edits[0].editor_name}</strong> on {formatDate(edits[0].edited_at)}
				{/if}
			</p>
			{#if recipe.box || recipe.meal_type}
				<div class="recipe-tags">
					{#if recipe.box}
						<a
							class={{ 'recipe-tag': true, [`box-${recipe.box}`]: true }}
							href={`/?box=${encodeURIComponent(recipe.box)}`}
						>
							<span class={{ 'box-dot': true, [recipe.box]: true }} aria-hidden="true"></span>
							{formatRecipeBox(recipe.box)}
						</a>
					{/if}
					{#if recipe.meal_type}
						<a class="recipe-tag" href={`/?meal_type=${encodeURIComponent(recipe.meal_type)}`}>
							{recipe.meal_type}
						</a>
					{/if}
				</div>
			{/if}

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
								class={{
									'block-text': true,
									'block-checkable': true,
									checked: !!checkedBlocks[block.block_index]
								}}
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

			{#if data.user && edits.length > 1}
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

	<section id="comments" class="comments-section no-print" aria-label="Comments">
		{#if data.user}
			<div class="comments-heading">
				<h2 id="comments-title">Comments</h2>
				<p>
					{comments.length === 0
						? 'No comments yet.'
						: `${comments.length} comment${comments.length === 1 ? '' : 's'}`}
				</p>
			</div>

			{#if formCommentError}
				<div class="notice" role="alert">{formCommentError}</div>
			{/if}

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
											{#if
												data.user.isAdmin || (comment.user_id && comment.user_id === data.user.id)
											}
												{#if confirmDeleteCommentId === comment.id}
													<div class="comment-confirm">
														<form
															method="POST"
															action="?/deleteComment"
															{@attach enhance(() => {
																return async ({ update }) => {
																	confirmDeleteCommentId = null;
																	await update();
																};
															})}
														>
															<input type="hidden" name="commentId" value={comment.id} />
															<button
																class="comment-delete"
																type="submit"
																aria-label={`Confirm deleting comment by ${comment.author}`}
															>
																Confirm
															</button>
														</form>
														<button
															class="comment-delete comment-delete-cancel"
															type="button"
															onclick={() => (confirmDeleteCommentId = null)}
														>
															Cancel
														</button>
													</div>
												{:else}
													<button
														class="comment-delete"
														type="button"
														aria-label={`Delete comment by ${comment.author}`}
														onclick={() => (confirmDeleteCommentId = comment.id)}
													>
														Delete?
													</button>
												{/if}
											{/if}
										</div>
									</div>
									<p>{comment.body}</p>
								</li>
							{/each}
						</ol>
					{/if}
				</div>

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
					{#if formError}
						<div class="notice" role="alert">{formError}</div>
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
			</div>
		{:else}
			<p class="comments-signin">
				<a href={`/login?next=${encodeURIComponent(`/recipes/${recipe.id}`)}`}>
					Sign in to view family notes and comments
				</a>
			</p>
		{/if}
	</section>
</div>

<dialog
	bind:this={lightboxDialog}
	class="lightbox no-print"
	aria-label={`Original recipe card for ${recipe.title}`}
	onclose={closeLightbox}
	onclick={onLightboxClick}
>
	<div class="lightbox-bar">
		{#if data.user && recipe.source_filename}
			<span>{recipe.source_filename}</span>
		{:else}
			<span></span>
		{/if}
		<div class="lightbox-controls">
			<button
				class="btn secondary small"
				type="button"
				onclick={() => (rotation = (rotation + 90) % 360)}
			>
				Rotate 90°
			</button>
			<button class="btn small lightbox-close" type="button" onclick={closeLightbox}>Close</button>
		</div>
	</div>
	<div class="lightbox-stage">
		<img
			src={recipe.has_original ? `/api/recipes/${recipe.id}/image` : '/sample-card.jpg'}
			alt={`Original recipe card for ${recipe.title}`}
			style:transform={`rotate(${rotation}deg)`}
		/>
	</div>
</dialog>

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

	.image-panel figcaption .source-name {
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

	.recipe-tags {
		display: flex;
		flex-wrap: wrap;
		gap: 8px;
		margin: -6px 0 16px;
	}

	.recipe-tag {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		padding: 3px 10px;
		border-radius: 999px;
		border: 1px solid var(--line-strong);
		background: var(--lilac-soft);
		color: var(--ink-soft);
		font-size: 12px;
		font-weight: 700;
		text-decoration: none;
		transition: border-color 0.15s ease;
	}

	.recipe-tag:hover {
		border-color: var(--violet);
	}

	.recipe-tag.box-brown {
		background: #f8efe8;
		border-color: rgba(138, 86, 52, 0.3);
		color: #6b4125;
	}

	.recipe-tag.box-green {
		background: var(--green-soft);
		border-color: rgba(63, 125, 88, 0.3);
		color: #2d5a41;
	}

	.box-dot {
		width: 8px;
		height: 8px;
		border-radius: 999px;
		flex: 0 0 auto;
	}

	.box-dot.brown {
		background: #8a5634;
	}

	.box-dot.green {
		background: #3f7d58;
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
		transition:
			background 0.12s ease,
			opacity 0.12s ease;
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

	.comment-confirm {
		display: flex;
		align-items: center;
		gap: 8px;
	}

	.comment-delete-cancel {
		color: var(--muted);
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

	.comments-signin {
		margin: 0;
		font-size: 13px;
		color: var(--muted);
	}

	.comments-signin a {
		color: var(--plum);
	}

	.lightbox {
		position: fixed;
		inset: 0;
		z-index: 100;
		width: 100vw;
		height: 100vh;
		max-width: none;
		max-height: none;
		margin: 0;
		padding: 18px;
		border: 0;
		background: rgba(24, 12, 38, 0.92);
		color: #f4eefb;
	}

	.lightbox[open] {
		display: grid;
		grid-template-rows: auto minmax(0, 1fr);
		gap: 14px;
	}

	.lightbox::backdrop {
		background: transparent;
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
		min-width: 0;
		min-height: 0;
		padding: 12px;
		overflow: auto;
		overscroll-behavior: contain;
	}

	.lightbox-stage img {
		max-width: 100%;
		max-height: 100%;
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
