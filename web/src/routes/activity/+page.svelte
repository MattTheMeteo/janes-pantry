<script lang="ts">
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	let active = $derived(
		data.jobs.filter((job) => job.status === 'queued' || job.status === 'processing').length
	);

	function when(value: string | null): string {
		if (!value) return '—';
		return value.replace('T', ' ').slice(0, 16) + ' UTC';
	}
</script>

<svelte:head>
	<title>Activity · Jane's Pantry</title>
	{#if active > 0}
		<meta http-equiv="refresh" content="10" />
	{/if}
</svelte:head>

<div class="activity-shell">
	<div class="activity-head">
		<div>
			<h1>The reading queue</h1>
			<p>
				Uploaded recipes wait here while the home computer reads them. This page refreshes
				while something is waiting.
			</p>
		</div>
		<a class="btn" href="/upload">Add a recipe</a>
	</div>

	{#if data.uploaded > 0}
		<div class="queued-note" role="status">
			Added {data.uploaded} file{data.uploaded === 1 ? '' : 's'} to the queue. The home
			computer will pick {data.uploaded === 1 ? 'it' : 'them'} up when it is running.
		</div>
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
		<p class="worker-hint">
			Nothing moving? Start the local worker on the home computer:
			<code>uv run python -m janes_pantry.cloud_worker --url &lt;site-url&gt;</code>
		</p>
	{/if}

	{#if data.jobs.length === 0}
		<div class="empty-state">
			<h2>No recipes waiting</h2>
			<p>Upload a recipe card or PDF and its progress will appear here.</p>
			<a class="btn" href="/upload">Add a recipe</a>
		</div>
	{:else}
		<div class="jobs-ledger">
			<div class="job-row job-head">
				<span>File</span>
				<span>Status</span>
				<span>Added</span>
				<span></span>
			</div>
			{#each data.jobs as job (job.id)}
				<div class="job-row">
					<div class="job-file">
						<span class="file-badge">{job.filename.split('.').pop()?.toUpperCase() || 'FILE'}</span>
						<div>
							<strong>{job.filename}</strong>
							{#if job.error}
								<span class="error-text">{job.error}</span>
							{:else if job.status === 'done'}
								<span class="job-meta">Recipe is ready to read</span>
							{:else if job.status === 'processing'}
								<span class="job-meta">Being read on the home computer</span>
							{:else if job.status === 'queued'}
								<span class="job-meta">Waiting for the home computer</span>
							{:else}
								<span class="job-meta">Could not be read</span>
							{/if}
						</div>
					</div>
					<div>
						<span class="status-pill {job.status}">{job.status}</span>
					</div>
					<div class="when">{when(job.created_at)}</div>
					<div class="job-action">
						{#if job.status === 'done' && job.recipe_id}
							<a class="open-link" href={`/recipes/${job.recipe_id}`}>Open recipe</a>
						{:else}
							<span class="dash">—</span>
						{/if}
					</div>
				</div>
			{/each}
		</div>
	{/if}
</div>

<style>
	.activity-shell {
		display: grid;
		gap: 20px;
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
		font-size: clamp(40px, 5vw, 64px);
		line-height: 1;
		font-weight: 500;
		letter-spacing: -0.035em;
		margin: 0 0 12px;
	}

	.activity-head p {
		margin: 0;
		max-width: 52ch;
		color: var(--muted);
		font-size: 15px;
		line-height: 1.6;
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
		box-shadow: 5px 5px 0 var(--lilac);
	}

	.ledger-cell {
		padding: 16px 18px;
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
		font-size: 32px;
		line-height: 1;
		font-weight: 500;
	}

	.worker-hint {
		margin: 0;
		font-size: 12px;
		color: var(--muted);
	}

	.worker-hint code {
		font-size: 11.5px;
		background: var(--lilac-soft);
		color: var(--plum);
		padding: 2px 5px;
		border-radius: 2px;
	}

	.jobs-ledger {
		background: var(--card);
		border: 1px solid var(--line-strong);
		border-radius: 3px;
		overflow: hidden;
	}

	.job-row {
		display: grid;
		grid-template-columns: minmax(0, 1.7fr) 130px 165px 90px;
		align-items: center;
		gap: 16px;
		padding: 13px 17px;
		border-bottom: 1px solid var(--line);
		font-size: 13px;
	}

	.job-row:last-child {
		border-bottom: 0;
	}

	.job-head {
		background: #f8f2ff;
		color: var(--muted);
		font-size: 11px;
		font-weight: 700;
		padding-top: 9px;
		padding-bottom: 9px;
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
		box-shadow: 2px 2px 0 rgba(110, 72, 161, 0.14);
		font-size: 9px;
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
		font-size: 11px;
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
		font-size: 11px;
		white-space: nowrap;
	}

	.job-action {
		text-align: right;
	}

	.open-link {
		color: var(--violet);
		font-weight: 700;
		text-decoration: none;
		white-space: nowrap;
		border-bottom: 1px solid rgba(110, 72, 161, 0.35);
	}

	.dash {
		color: var(--muted);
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

		.job-head {
			display: none;
		}

		.job-row {
			grid-template-columns: minmax(0, 1fr) auto;
			row-gap: 7px;
		}

		.job-row > :nth-child(3) {
			grid-column: 1;
		}

		.job-row > :nth-child(4) {
			grid-column: 2;
			grid-row: 2;
		}
	}
</style>
