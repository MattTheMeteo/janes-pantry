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
	<div class="top">
		<div>
			<div class="eyebrow">Upload queue</div>
			<h1 class="serif">Activity</h1>
			<p>Watch uploaded cards move through the home OCR worker.</p>
		</div>
		<a class="btn" href="/upload">↑ Add a recipe card</a>
	</div>

	{#if data.uploaded > 0}
		<div class="queued-notice" role="status">
			Added {data.uploaded} file{data.uploaded === 1 ? '' : 's'} to the queue. The home OCR worker
			will pick {data.uploaded === 1 ? 'it' : 'them'} up when it is running.
		</div>
	{/if}

	<div class="stat-grid">
		<div class="stat card">
			<span class="stat-number">{data.counts.queued}</span>
			<span class="stat-label">Queued</span>
		</div>
		<div class="stat card">
			<span class="stat-number">{data.counts.processing}</span>
			<span class="stat-label">Processing</span>
		</div>
		<div class="stat card">
			<span class="stat-number">{data.counts.done}</span>
			<span class="stat-label">Done</span>
		</div>
		<div class="stat card">
			<span class="stat-number">{data.counts.failed}</span>
			<span class="stat-label">Failed</span>
		</div>
	</div>

	{#if active > 0}
		<div class="worker-hint">
			<strong>Worker is idle?</strong> Start the local OCR worker on the GPU machine:
			<code>uv run python -m janes_pantry.cloud_worker --url &lt;this-site-url&gt;</code>
		</div>
	{/if}

	{#if data.jobs.length === 0}
		<div class="card empty-state">
			<h2>Nothing in the queue yet</h2>
			<p>Upload a recipe card or PDF and its processing status will show up here.</p>
			<a class="btn" href="/upload">Upload recipes</a>
		</div>
	{:else}
		<div class="jobs card">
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
							{:else}
								<span class="job-meta">
									{job.status === 'done' ? 'OCR complete' : job.status === 'processing' ? 'Reading on home GPU…' : job.status === 'queued' ? 'Waiting for worker' : 'Failed'}
								</span>
							{/if}
						</div>
					</div>
					<div>
						<span class="status-pill {job.status}">{job.status}</span>
					</div>
					<div class="when">{when(job.created_at)}</div>
					<div class="job-action">
						{#if job.status === 'done' && job.recipe_id}
							<a class="open-link" href={`/recipes/${job.recipe_id}`}>Open →</a>
						{:else}
							<span class="muted">—</span>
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

	.top {
		display: flex;
		align-items: end;
		justify-content: space-between;
		gap: 20px;
		margin-bottom: 4px;
	}

	h1 {
		font-size: clamp(38px, 5vw, 54px);
		font-weight: 500;
		letter-spacing: -0.03em;
		margin: 12px 0 6px;
	}

	.top p {
		margin: 0;
		color: var(--muted);
		font-size: 15px;
	}

	.queued-notice,
	.worker-hint {
		padding: 12px 15px;
		border-radius: 11px;
		background: var(--green-soft);
		border: 1px solid rgba(53, 115, 80, 0.18);
		color: #2d5d40;
		font-size: 13px;
		line-height: 1.5;
	}

	.worker-hint {
		background: #f8edda;
		border-color: rgba(152, 99, 58, 0.2);
		color: #77502e;
	}

	.worker-hint code {
		font-size: 12px;
		background: rgba(255, 255, 255, 0.55);
		padding: 2px 5px;
		border-radius: 4px;
	}

	.stat-grid {
		display: grid;
		grid-template-columns: repeat(4, minmax(0, 1fr));
		gap: 12px;
	}

	.stat {
		padding: 14px 16px;
		display: grid;
		gap: 3px;
	}

	.stat-number {
		font-family: 'Iowan Old Style', Georgia, serif;
		font-size: 30px;
		line-height: 1;
	}

	.stat-label {
		font-size: 11px;
		text-transform: uppercase;
		letter-spacing: 0.09em;
		color: var(--muted);
		font-weight: 700;
	}

	.jobs {
		overflow: hidden;
	}

	.job-row {
		display: grid;
		grid-template-columns: minmax(0, 1.8fr) 130px 160px 70px;
		align-items: center;
		gap: 14px;
		padding: 13px 16px;
		border-bottom: 1px solid rgba(88, 66, 34, 0.1);
		font-size: 13px;
	}

	.job-row:last-child {
		border-bottom: 0;
	}

	.job-head {
		background: #f8f3e9;
		color: #8f8372;
		font-size: 10px;
		text-transform: uppercase;
		letter-spacing: 0.09em;
		font-weight: 700;
		padding-top: 10px;
		padding-bottom: 10px;
	}

	.job-file {
		display: flex;
		align-items: center;
		gap: 10px;
		min-width: 0;
	}

	.file-badge {
		width: 38px;
		height: 44px;
		border-radius: 5px;
		display: grid;
		place-items: center;
		background: #f6f1e8;
		border: 1px solid rgba(88, 66, 34, 0.16);
		font-size: 9px;
		font-weight: 800;
		letter-spacing: 0.03em;
		color: #8d7e69;
		flex: 0 0 auto;
	}

	.job-file strong {
		display: block;
		white-space: nowrap;
		overflow: hidden;
		text-overflow: ellipsis;
		font-weight: 600;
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
		color: #9a3b2f;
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
		color: #996144;
		font-weight: 650;
		text-decoration: none;
		white-space: nowrap;
	}

	@media (max-width: 760px) {
		.top {
			align-items: start;
			flex-direction: column;
		}

		.stat-grid {
			grid-template-columns: repeat(2, 1fr);
		}

		.job-head {
			display: none;
		}

		.job-row {
			grid-template-columns: minmax(0, 1fr) auto;
			row-gap: 6px;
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
