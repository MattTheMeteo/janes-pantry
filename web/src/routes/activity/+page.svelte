<script lang="ts">
	import { enhance } from '$app/forms';
	import { refreshAll } from '$app/navigation';
	import { formatRelativeTime } from '#lib/recipes';
	import type { PageProps } from './$types';

	let { data, form }: PageProps = $props();
	let active = $derived(data.counts.queued + data.counts.processing);
	let refreshing = $state(false);
	let pageVisible = $state(true);
	let confirmingDelete = $state<string | null>(null);

	async function refresh() {
		refreshing = true;
		try {
			await refreshAll();
		} finally {
			refreshing = false;
		}
	}

	$effect(() => {
		const onVisibilityChange = () => {
			const nextVisible = document.visibilityState === 'visible';
			if (nextVisible && !pageVisible && active > 0) {
				void refreshAll();
			}
			pageVisible = nextVisible;
		};
		pageVisible = document.visibilityState === 'visible';
		document.addEventListener('visibilitychange', onVisibilityChange);
		return () => document.removeEventListener('visibilitychange', onVisibilityChange);
	});

	$effect(() => {
		if (active === 0 || !pageVisible) return;
		const timer = setInterval(() => {
			void refreshAll();
		}, 10000);
		return () => clearInterval(timer);
	});
</script>

<svelte:head>
	<title>Activity · Jane's Pantry</title>
</svelte:head>

<div class="activity-shell">
	<div class="activity-head">
		<div>
			<h1>The reading queue</h1>
			<p>
				Uploaded recipes wait here while they're read. This page updates on its own while something
				is waiting.
			</p>
		</div>
		<div class="head-actions">
			<button class="btn secondary" type="button" onclick={refresh} disabled={refreshing}>
				{refreshing ? 'Refreshing…' : 'Refresh'}
			</button>
			<a class="btn" href="/upload">Add a recipe</a>
		</div>
	</div>

	{#if data.uploaded > 0}
		<div class="queued-note" role="status">
			Added {data.uploaded} file{data.uploaded === 1 ? '' : 's'} to the queue. It will be read when
			the reader is running.
		</div>
	{/if}
	{#if form?.message}
		<div class="queued-note" role="status">{form.message}</div>
	{/if}
	{#if form?.error}
		<div class="notice" role="alert">{form.error}</div>
	{/if}

	<div class="ledger-strip">
		<div class="ledger-cell">
			<span class="ledger-label">Waiting</span>
			<strong>{data.counts.queued}</strong>
		</div>
		<div class="ledger-cell">
			<span class="ledger-label">Being read</span>
			<strong>{data.counts.processing}</strong>
		</div>
		<div class="ledger-cell">
			<span class="ledger-label">Finished</span>
			<strong>{data.counts.done}</strong>
		</div>
		<div class="ledger-cell">
			<span class="ledger-label">Needs attention</span>
			<strong>{data.counts.failed}</strong>
		</div>
	</div>

	{#if active > 0}
		<details class="worker-help">
			<summary>Need help starting the reader?</summary>
			<p>
				Start the local OCR worker on the computer that runs the model:
				<code>uv run python -m janes_pantry.cloud_worker --url &lt;site-url&gt;</code>
			</p>
		</details>
	{/if}

	{#if data.jobs.length === 0}
		<div class="empty-state">
			<h2>No recipes waiting</h2>
			<p>Upload a recipe card or PDF and its progress will appear here.</p>
			<a class="btn" href="/upload">Add a recipe</a>
		</div>
	{:else}
		<div class="table-wrap">
			<table class="jobs-ledger">
				<caption class="visually-hidden">
					Uploaded recipe files and their reading status
				</caption>
				<thead>
					<tr>
						<th scope="col">File</th>
						<th scope="col">Status</th>
						<th scope="col">Added</th>
						<th scope="col"><span class="visually-hidden">Recipe link</span></th>
					</tr>
				</thead>
				<tbody>
					{#each data.jobs as job (job.id)}
						<tr>
							<td>
								<div class="job-file">
									<span class="file-badge">
										{job.filename.split('.').pop()?.toUpperCase() || 'FILE'}
									</span>
									<div>
										<strong>{job.filename}</strong>
										{#if job.error}
											<span class="error-text">{job.error}</span>
										{:else if job.status === 'done'}
											<span class="job-meta">Recipe is ready to read</span>
										{:else if job.status === 'processing'}
											<span class="job-meta">Being read</span>
										{:else if job.status === 'queued'}
											<span class="job-meta">Waiting to be read</span>
										{:else}
											<span class="job-meta">Could not be read</span>
										{/if}
									</div>
								</div>
							</td>
							<td><span class="status-pill {job.status}">{job.status}</span></td>
							<td class="when" title={job.created_at ?? undefined}>
								{formatRelativeTime(job.created_at)}
							</td>
							<td class="job-action">
								<div class="job-actions-row">
									{#if job.status === 'done' && job.recipe_id}
										<a class="open-link" href={`/recipes/${job.recipe_id}`}>Open recipe</a>
									{/if}
									{#if job.status === 'failed' || job.status === 'processing'}
										<form
											method="POST"
											action="?/retry"
											{@attach enhance(() => {
												return async ({ update }) => {
													await update();
												};
											})}
										>
											<input type="hidden" name="jobId" value={job.id} />
											<button class="action-link" type="submit">Retry</button>
										</form>
									{/if}
									{#if
										job.status !== 'processing' &&
										data.user &&
										(data.user.isAdmin || (job.user_id && job.user_id === data.user.id))
									}
										{#if confirmingDelete === job.id}
											<span class="confirm-label">Remove?</span>
											<form
												method="POST"
												action="?/delete"
												{@attach enhance(() => {
													return async ({ update }) => {
														confirmingDelete = null;
														await update();
													};
												})}
											>
												<input type="hidden" name="jobId" value={job.id} />
												<button class="action-link danger" type="submit">Confirm</button>
											</form>
											<button
												class="action-link"
												type="button"
												onclick={() => (confirmingDelete = null)}
											>
												Cancel
											</button>
										{:else}
											<button
												class="action-link danger"
												type="button"
												onclick={() => (confirmingDelete = job.id)}
											>
												Remove
											</button>
										{/if}
									{/if}
								</div>
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
	{/if}
</div>

<style>
	.activity-shell {
		display: grid;
		gap: 18px;
	}

	.activity-head {
		display: flex;
		align-items: end;
		justify-content: space-between;
		gap: 28px;
		margin-bottom: 2px;
	}

	h1 {
		font-family: var(--display);
		font-size: clamp(36px, 4.4vw, 50px);
		line-height: 1;
		font-weight: 500;
		letter-spacing: -0.03em;
		margin: 0 0 10px;
	}

	.activity-head p {
		margin: 0;
		max-width: 54ch;
		color: var(--muted);
		font-size: 14px;
		line-height: 1.6;
	}

	.head-actions {
		display: flex;
		gap: 10px;
		flex-wrap: wrap;
	}

	.queued-note {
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
		gap: 3px;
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
		line-height: 1;
		font-weight: 500;
	}

	.worker-help {
		border: 1px solid var(--line);
		border-radius: 3px;
		background: #faf5ff;
		padding: 10px 13px;
		font-size: 13px;
		color: var(--muted);
	}

	.worker-help summary {
		cursor: pointer;
		font-weight: 700;
		color: var(--plum);
		min-height: 40px;
		display: flex;
		align-items: center;
	}

	.worker-help p {
		margin: 8px 0 2px;
		line-height: 1.6;
	}

	.worker-help code {
		font-size: 12px;
		background: var(--lilac-soft);
		color: var(--plum);
		padding: 2px 5px;
		border-radius: 2px;
	}

	.table-wrap {
		background: var(--card);
		border: 1px solid var(--line-strong);
		border-radius: 3px;
		overflow-x: auto;
	}

	.jobs-ledger {
		width: 100%;
		min-width: 640px;
		border-collapse: collapse;
		font-size: 13px;
	}

	.jobs-ledger th {
		background: #f8f2ff;
		color: var(--muted);
		font-size: 12px;
		font-weight: 700;
		text-align: left;
		padding: 9px 16px;
		border-bottom: 1px solid var(--line);
	}

	.jobs-ledger td {
		padding: 12px 16px;
		border-bottom: 1px solid var(--line);
		vertical-align: middle;
	}

	.jobs-ledger tbody tr:last-child td {
		border-bottom: 0;
	}

	.job-file {
		display: flex;
		align-items: center;
		gap: 11px;
		min-width: 0;
	}

	.file-badge {
		width: 40px;
		height: 46px;
		border-radius: 2px;
		display: grid;
		place-items: center;
		background: var(--lilac-soft);
		border: 1px solid rgba(110, 72, 161, 0.22);
		font-size: 11px;
		font-weight: 800;
		color: var(--plum);
		flex: 0 0 auto;
	}

	.job-file strong {
		display: block;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
		font-weight: 700;
	}

	.job-meta,
	.error-text {
		display: block;
		font-size: 12px;
		margin-top: 2px;
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.job-meta {
		color: var(--muted);
	}

	.error-text {
		color: var(--red);
	}

	.when {
		color: var(--muted);
		font-size: 12px;
		white-space: nowrap;
	}

	.job-action {
		text-align: right;
	}

	.job-actions-row {
		display: inline-flex;
		align-items: center;
		justify-content: flex-end;
		flex-wrap: wrap;
		gap: 4px 12px;
	}

	.confirm-label {
		font-size: 12px;
		font-weight: 700;
		color: var(--muted);
	}

	.action-link {
		min-height: 36px;
		border: 0;
		background: transparent;
		color: var(--violet);
		font-size: 12px;
		font-weight: 700;
		padding: 4px 2px;
		cursor: pointer;
		text-decoration: underline;
	}

	.action-link.danger {
		color: var(--red);
	}

	.open-link {
		display: inline-flex;
		align-items: center;
		min-height: 40px;
		color: var(--violet);
		font-size: 12px;
		font-weight: 700;
		text-decoration: none;
		white-space: nowrap;
		border-bottom: 1px solid rgba(110, 72, 161, 0.35);
	}

	.visually-hidden {
		position: absolute;
		width: 1px;
		height: 1px;
		padding: 0;
		margin: -1px;
		overflow: hidden;
		clip: rect(0, 0, 0, 0);
		white-space: nowrap;
		border: 0;
	}

	@media (max-width: 700px) {
		.jobs-ledger {
			min-width: 0;
		}

		.jobs-ledger th,
		.jobs-ledger td {
			padding: 10px 8px;
		}

		.jobs-ledger th:nth-child(2),
		.jobs-ledger td:nth-child(2) {
			width: 76px;
		}

		.jobs-ledger th:nth-child(3),
		.jobs-ledger td:nth-child(3) {
			display: none;
		}

		.jobs-ledger th:nth-child(4),
		.jobs-ledger td:nth-child(4) {
			width: 90px;
		}

		.job-file {
			gap: 8px;
		}

		.file-badge {
			width: 32px;
			height: 38px;
		}

		.job-file > div {
			min-width: 0;
		}

		.open-link {
			white-space: normal;
			line-height: 1.2;
		}
	}

	@media (max-width: 820px) {
		.activity-head {
			align-items: start;
			flex-direction: column;
			gap: 16px;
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
	}
</style>
