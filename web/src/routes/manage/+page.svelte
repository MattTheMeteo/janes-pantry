<script lang="ts">
	import { enhance } from '$app/forms';
	import { formatRelativeTime } from '#lib/recipes';
	import type { PageProps } from './$types';

	let { data, form }: PageProps = $props();
	let overview = $derived(data.overview);

	let fromAuthor = $derived(
		(form && 'fromAuthor' in form ? form.fromAuthor : undefined) ??
			overview.authors[0]?.author ??
			''
	);
	let toAuthor = $derived((form && 'toAuthor' in form ? form.toAuthor : undefined) ?? '');
	let renaming = $state(false);
	let mergeConfirmed = $state(false);

	let normalizedToAuthor = $derived(String(toAuthor ?? '').trim());
	let normalizedFromAuthor = $derived(String(fromAuthor ?? '').trim());
	let isMerge = $derived(
		normalizedToAuthor !== '' &&
			normalizedToAuthor !== normalizedFromAuthor &&
			overview.authors.some((entry) => entry.author === normalizedToAuthor)
	);
</script>

<svelte:head>
	<title>Manage · Jane's Pantry</title>
</svelte:head>

<div class="manage-shell">
	<div class="manage-head">
		<div>
			<h1>Manage the pantry</h1>
			<p>
				Keep author names tidy, check on the reading queue, and download a full backup of the family
				recipe box.
			</p>
		</div>
		<a class="btn secondary" href="/activity">View queue</a>
	</div>

	{#if form?.message}
		<div class="status-note" role="status">{form.message}</div>
	{/if}
	{#if form?.error}
		<div class="notice" role="alert">{form.error}</div>
	{/if}

	<div class="ledger-strip">
		<div class="ledger-cell">
			<span class="ledger-label">Recipes</span>
			<strong>{overview.recipeCount}</strong>
		</div>
		<div class="ledger-cell">
			<span class="ledger-label">Comments</span>
			<strong>{overview.commentCount}</strong>
		</div>
		<div class="ledger-cell">
			<span class="ledger-label">Saved edits</span>
			<strong>{overview.editCount}</strong>
		</div>
		<div class="ledger-cell">
			<span class="ledger-label">Last reader run</span>
			<strong class="time-value" title={overview.lastWorkerClaimAt ?? undefined}>
				{overview.lastWorkerClaimAt ? formatRelativeTime(overview.lastWorkerClaimAt) : 'Never'}
			</strong>
		</div>
	</div>

	<div class="manage-grid">
		<section class="panel" aria-labelledby="authors-title">
			<h2 id="authors-title">Authors &amp; cooks</h2>
			<p class="panel-copy">
				Rename or merge author names across recipes so the homepage filter chips stay clean.
			</p>

			{#if overview.authors.length === 0}
				<p class="muted">No recipes saved yet.</p>
			{:else}
				<ul class="author-list">
					{#each overview.authors as entry (entry.author)}
						<li>
							<span>{entry.author}</span>
							<strong>{entry.count}</strong>
						</li>
					{/each}
				</ul>

				<form
					class="rename-form"
					method="POST"
					action="?/renameAuthor"
					{@attach enhance(() => {
						renaming = true;
						return async ({ result, update }) => {
							renaming = false;
							if (result.type === 'success') {
								toAuthor = '';
								mergeConfirmed = false;
							}
							await update({ reset: false });
						};
					})}
				>
					<label class="field">
						<span>Current author</span>
						<select
							name="fromAuthor"
							bind:value={fromAuthor}
							onchange={() => (mergeConfirmed = false)}
							required
						>
							{#each overview.authors as entry (entry.author)}
								<option value={entry.author}>{entry.author} ({entry.count})</option>
							{/each}
						</select>
					</label>
					<label class="field">
						<span>Rename or merge into</span>
						<input
							name="toAuthor"
							bind:value={toAuthor}
							oninput={() => (mergeConfirmed = false)}
							required
							maxlength="120"
							placeholder="e.g. Jane Moore"
						/>
					</label>
					{#if isMerge}
						<div class="merge-warning" role="alert">
							<p>
								<strong>
									This will merge “{normalizedFromAuthor}” into “{normalizedToAuthor}”.
								</strong>
								All recipes from both names will share one author, and this merge cannot be undone
								automatically.
							</p>
							<label class="merge-confirm">
								<input type="checkbox" bind:checked={mergeConfirmed} required />
								<span>I understand this is an irreversible merge.</span>
							</label>
						</div>
					{/if}
					<button class="btn" type="submit" disabled={renaming || (isMerge && !mergeConfirmed)}>
						{renaming ? 'Updating…' : 'Rename author'}
					</button>
				</form>
			{/if}
		</section>

		<section class="panel" aria-labelledby="backup-title">
			<h2 id="backup-title">Backup &amp; export</h2>
			<p class="panel-copy">
				Download a JSON snapshot of every recipe, text block, edit signature, and family comment
				stored in D1.
			</p>
			<div class="backup-meta">
				<span>Queue status:</span>
				<strong>
					{overview.jobCounts.queued} waiting · {overview.jobCounts.processing} reading ·
					{overview.jobCounts.failed} failed
				</strong>
			</div>
			<a class="btn" href="/manage/export" data-sveltekit-reload>Download JSON backup</a>
		</section>
	</div>
</div>

<style>
	.manage-shell {
		display: grid;
		gap: 20px;
	}

	.manage-head {
		display: flex;
		align-items: end;
		justify-content: space-between;
		gap: 24px;
	}

	h1 {
		font-family: var(--display);
		font-size: clamp(36px, 4.4vw, 50px);
		line-height: 1;
		font-weight: 500;
		letter-spacing: -0.03em;
		margin: 0 0 10px;
	}

	.manage-head p {
		margin: 0;
		max-width: 54ch;
		color: var(--muted);
		font-size: 14px;
		line-height: 1.6;
	}

	.status-note {
		padding: 12px 15px;
		border-left: 4px solid var(--leaf);
		background: var(--green-soft);
		color: #2d5a41;
		font-size: 13px;
	}

	.ledger-strip {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		background: var(--card);
		border: 1px solid var(--line-strong);
		border-radius: 3px;
	}

	.ledger-cell {
		padding: 14px 17px;
		border-right: 1px solid var(--line);
		display: grid;
		gap: 4px;
	}

	.ledger-cell:last-child {
		border-right: 0;
	}

	.ledger-label {
		font-size: 12px;
		color: var(--muted);
	}

	.ledger-cell strong {
		font-family: var(--display);
		font-size: 29px;
		line-height: 1.05;
		font-weight: 500;
	}

	.ledger-cell strong.time-value {
		font-size: 20px;
		align-self: end;
	}

	.manage-grid {
		display: grid;
		grid-template-columns: minmax(0, 1.15fr) minmax(0, 0.85fr);
		gap: 24px;
		align-items: start;
	}

	.panel {
		padding: 22px 24px 24px;
		background: var(--card);
		border: 1px solid var(--line-strong);
		border-top: 4px solid var(--violet);
		border-radius: 3px;
		display: grid;
		gap: 14px;
	}

	.panel h2 {
		font-family: var(--display);
		font-size: 26px;
		font-weight: 500;
		margin: 0;
	}

	.panel-copy {
		margin: 0;
		font-size: 14px;
		line-height: 1.55;
		color: var(--muted);
	}

	.author-list {
		list-style: none;
		margin: 0;
		padding: 0;
		border: 1px solid var(--line);
		border-radius: 3px;
		background: #faf5ff;
	}

	.author-list li {
		display: flex;
		justify-content: space-between;
		align-items: center;
		padding: 9px 12px;
		border-bottom: 1px solid var(--line);
		font-size: 14px;
	}

	.author-list li:last-child {
		border-bottom: 0;
	}

	.author-list strong {
		color: var(--plum);
		font-size: 13px;
	}

	.rename-form {
		display: grid;
		gap: 12px;
		padding-top: 6px;
	}

	.field {
		display: grid;
		gap: 6px;
		font-size: 12px;
		font-weight: 700;
		color: var(--muted);
	}

	.field select,
	.field input {
		width: 100%;
		font-family: 'Karla', ui-sans-serif, system-ui, sans-serif;
		font-size: 15px;
		color: var(--ink);
		background: #faf5ff;
		border: 1px solid rgba(110, 72, 161, 0.28);
		border-radius: 3px;
		padding: 9px 10px;
	}

	.merge-warning {
		padding: 11px 13px;
		background: #fff4ed;
		border: 1px solid rgba(164, 78, 32, 0.3);
		border-left: 4px solid #a44e20;
		border-radius: 3px;
		font-size: 13px;
		color: #6b3418;
		display: grid;
		gap: 8px;
	}

	.merge-warning p {
		margin: 0;
		line-height: 1.5;
	}

	.merge-confirm {
		display: flex;
		align-items: center;
		gap: 8px;
		font-size: 12px;
		font-weight: 700;
	}

	.merge-confirm input {
		width: auto;
		padding: 0;
	}

	.rename-form .btn,
	.panel > .btn {
		justify-self: start;
	}

	.backup-meta {
		padding: 11px 13px;
		background: #faf5ff;
		border: 1px solid var(--line);
		border-radius: 3px;
		font-size: 13px;
		color: var(--muted);
		display: grid;
		gap: 4px;
	}

	.backup-meta strong {
		color: var(--ink-soft);
	}

	@media (max-width: 820px) {
		.manage-head {
			align-items: start;
			flex-direction: column;
			gap: 14px;
		}

		.ledger-strip {
			grid-template-columns: repeat(2, minmax(0, 1fr));
		}

		.ledger-cell:nth-child(2) {
			border-right: 0;
		}

		.ledger-cell:nth-child(-n + 2) {
			border-bottom: 1px solid var(--line);
		}

		.manage-grid {
			grid-template-columns: 1fr;
		}
	}
</style>
