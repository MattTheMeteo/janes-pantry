<script lang="ts">
	import type { PageProps } from './$types';

	let { form }: PageProps = $props();
	let selected = $state<string[]>([]);

	function onFilesChange(event: Event) {
		const input = event.currentTarget as HTMLInputElement;
		selected = Array.from(input.files ?? []).map((file) => file.name);
	}
</script>

<svelte:head>
	<title>Upload recipes · Jane's Pantry</title>
</svelte:head>

<div class="upload-shell">
	<div class="heading">
		<div class="eyebrow">Add to the recipe box</div>
		<h1 class="serif">Upload recipe cards</h1>
		<p>
			Choose one or many photos or PDFs. They’ll go into the activity queue and be read the next
			time the home OCR worker is running.
		</p>
	</div>

	{#if form?.error}
		<div class="notice" role="alert">{form.error}</div>
	{/if}

	<form class="card upload-form" method="POST" enctype="multipart/form-data">
		<label class="dropzone">
			<span class="drop-icon">↑</span>
			<span class="drop-copy">
				<strong>Drop or choose recipe cards</strong>
				<span>JPG, PNG, HEIC, TIFF, WebP, BMP, or PDF · up to 50 MB each</span>
			</span>
			<input
				type="file"
				name="files"
				multiple
				accept=".jpg,.jpeg,.png,.webp,.bmp,.tif,.tiff,.heic,.heif,.pdf,image/*,application/pdf"
				required
				onchange={onFilesChange}
			/>
		</label>

		{#if selected.length > 0}
			<div class="selected">
				<div class="selected-label">{selected.length} file{selected.length === 1 ? '' : 's'} ready</div>
				<ul>
					{#each selected as name}
						<li>{name}</li>
					{/each}
				</ul>
			</div>
		{/if}

		<div class="form-foot">
			<p class="muted">
				Files stay private to this family site. Images are stored in Cloudflare R2; OCR runs on
				our home GPU.
			</p>
			<button class="btn" type="submit">Upload to queue</button>
		</div>
	</form>
</div>

<style>
	.upload-shell {
		max-width: 760px;
		margin: 0 auto;
	}

	.heading {
		margin-bottom: 24px;
	}

	h1 {
		font-size: clamp(38px, 5vw, 54px);
		font-weight: 500;
		letter-spacing: -0.03em;
		margin: 14px 0 10px;
	}

	.heading p:last-child {
		margin: 0;
		color: var(--muted);
		font-size: 16px;
		line-height: 1.6;
		max-width: 600px;
	}

	.upload-form {
		padding: 22px;
		display: grid;
		gap: 18px;
	}

	.dropzone {
		display: flex;
		align-items: center;
		gap: 16px;
		padding: 24px;
		border: 1.5px dashed rgba(111, 86, 49, 0.36);
		border-radius: 14px;
		background: rgba(245, 239, 226, 0.55);
		cursor: pointer;
		position: relative;
	}

	.dropzone:hover {
		border-color: var(--accent);
		background: rgba(255, 250, 240, 0.8);
	}

	.dropzone input {
		position: absolute;
		inset: 0;
		opacity: 0;
		cursor: pointer;
		width: 100%;
	}

	.drop-icon {
		width: 46px;
		height: 46px;
		border-radius: 12px;
		display: grid;
		place-items: center;
		background: #f0e3cf;
		color: #815638;
		font-size: 22px;
		flex: 0 0 auto;
	}

	.drop-copy strong {
		display: block;
		font-size: 15px;
		margin-bottom: 4px;
	}

	.drop-copy span {
		display: block;
		font-size: 12px;
		color: var(--muted);
	}

	.selected {
		padding: 14px 16px;
		border-radius: 11px;
		background: #f7f2e8;
		border: 1px solid var(--line);
	}

	.selected-label {
		font-size: 12px;
		font-weight: 700;
		text-transform: uppercase;
		letter-spacing: 0.08em;
		color: var(--muted);
		margin-bottom: 8px;
	}

	.selected ul {
		margin: 0;
		padding-left: 18px;
		font-size: 13px;
		line-height: 1.7;
		color: #514a3f;
	}

	.form-foot {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 22px;
	}

	.form-foot p {
		margin: 0;
		font-size: 12px;
		line-height: 1.5;
	}

	@media (max-width: 620px) {
		.upload-form {
			padding: 16px;
		}

		.dropzone {
			padding: 18px;
		}

		.form-foot {
			align-items: stretch;
			flex-direction: column;
		}

		.form-foot .btn {
			width: 100%;
		}
	}
</style>
