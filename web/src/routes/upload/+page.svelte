<script lang="ts">
	import FlowerMark from '#lib/components/FlowerMark.svelte';
	import type { PageProps } from './$types';

	let { form }: PageProps = $props();
	let selectedFile = $state('');
	let dragging = $state(false);
	let fileInput: HTMLInputElement;

	function onFilesChange(event: Event) {
		const input = event.currentTarget as HTMLInputElement;
		selectedFile = input.files?.[0]?.name ?? '';
	}

	function onDragOver(event: DragEvent) {
		event.preventDefault();
		if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy';
		dragging = true;
	}

	function onDrop(event: DragEvent) {
		event.preventDefault();
		dragging = false;
		const dropped = event.dataTransfer?.files;
		if (!dropped || dropped.length === 0) return;
		if (dropped.length > 1) {
			if (fileInput) fileInput.value = '';
			selectedFile = 'Choose one file at a time for now.';
			return;
		}
		if (fileInput) {
			const transfer = new DataTransfer();
			transfer.items.add(dropped[0]);
			fileInput.files = transfer.files;
		}
		selectedFile = dropped[0].name;
	}
</script>

<svelte:head>
	<title>Upload a recipe · Jane's Pantry</title>
</svelte:head>

<div class="upload-layout">
	<section class="upload-intro">
		<FlowerMark size={42} />
		<h1>Tuck a recipe<br />into the box.</h1>
		<p>
			Choose one recipe card, clipping, or PDF. It will wait in the activity queue and be
			read the next time the reader is running.
		</p>
		<p class="small-print">
			Photos stay private. Reading uses our local AI model, not an outside service.
		</p>
	</section>

	<section class="upload-panel">
		{#if form?.error}
			<div class="notice" role="alert">{form.error}</div>
		{/if}

		<form class="upload-form" method="POST" enctype="multipart/form-data">
			<label
				class={{ dropzone: true, dragging }}
				ondragenter={(event) => {
					event.preventDefault();
					dragging = true;
				}}
				ondragover={onDragOver}
				ondragleave={() => (dragging = false)}
				ondrop={onDrop}
			>
				<span class="drop-icon" aria-hidden="true">+</span>
				<span class="drop-copy">
					<strong>Choose one recipe photo or PDF</strong>
					<span>JPG, PNG, HEIC, TIFF, WebP, BMP, or PDF. One file at a time, up to 50 MB.</span>
				</span>
				<input
					bind:this={fileInput}
					type="file"
					name="file"
					accept=".jpg,.jpeg,.png,.webp,.bmp,.tif,.tiff,.heic,.heif,.pdf,image/*,application/pdf"
					required
					onchange={onFilesChange}
				/>
			</label>

			{#if selectedFile}
				<div class="selected-file">
					<span>Selected file</span>
					<strong>{selectedFile}</strong>
				</div>
			{/if}

			<div class="form-foot">
				<a class="btn secondary" href="/">Cancel</a>
				<button class="btn" type="submit">Queue for reading</button>
			</div>
		</form>
	</section>
</div>

<style>
	.upload-layout {
		display: grid;
		grid-template-columns: minmax(0, 0.86fr) minmax(0, 1.14fr);
		gap: 58px;
		align-items: center;
		padding: 34px 0 44px;
	}

	.upload-intro h1 {
		font-family: var(--display);
		font-size: clamp(42px, 5.5vw, 68px);
		line-height: 0.98;
		letter-spacing: -0.04em;
		font-weight: 500;
		margin: 20px 0 20px;
	}

	.upload-intro p {
		font-size: 17px;
		line-height: 1.65;
		color: #4d3a61;
		max-width: 39ch;
		margin: 0 0 15px;
	}

	.upload-intro .small-print {
		font-size: 13px;
		color: var(--muted);
		max-width: 42ch;
		margin: 0;
	}

	.upload-panel {
		position: relative;
		padding: 20px;
		background: var(--card);
		border: 1px solid var(--line-strong);
		border-radius: 4px;
	}

	.upload-panel::before {
		content: '';
		position: absolute;
		inset: 9px;
		border: 1px solid rgba(110, 72, 161, 0.12);
		pointer-events: none;
	}

	.upload-panel > :global(.notice) {
		margin-bottom: 14px;
		position: relative;
		z-index: 1;
	}

	.upload-form {
		display: grid;
		gap: 18px;
		position: relative;
		z-index: 1;
	}

	.dropzone {
		display: flex;
		align-items: center;
		gap: 15px;
		padding: 24px 20px;
		min-height: 190px;
		border: 1.5px dashed rgba(110, 72, 161, 0.45);
		background: #faf5ff;
		cursor: pointer;
		position: relative;
	}

	.dropzone:hover,
	.dropzone:focus-within,
	.dropzone.dragging {
		border-color: var(--violet);
		background: #f6ecff;
	}

	.dropzone:focus-within {
		outline: 3px solid var(--violet-bright);
		outline-offset: 3px;
	}

	.dropzone input {
		position: absolute;
		inset: 0;
		opacity: 0;
		width: 100%;
		height: 100%;
		cursor: pointer;
	}

	.drop-icon {
		width: 44px;
		height: 44px;
		border-radius: 50%;
		display: grid;
		place-items: center;
		flex: 0 0 auto;
		background: var(--lilac-soft);
		color: var(--violet);
		font-size: 27px;
		font-weight: 400;
		line-height: 1;
	}

	.drop-copy strong {
		display: block;
		font-family: var(--display);
		font-size: 20px;
		font-weight: 500;
		line-height: 1.2;
		margin-bottom: 5px;
	}

	.drop-copy span {
		display: block;
		font-size: 13px;
		color: var(--muted);
		line-height: 1.5;
	}

	.selected-file {
		padding: 12px 14px;
		background: var(--lilac-soft);
		border-left: 3px solid var(--violet);
		display: grid;
		gap: 2px;
		font-size: 13px;
	}

	.selected-file span {
		color: var(--muted);
	}

	.selected-file strong {
		font-weight: 600;
		word-break: break-word;
	}

	.form-foot {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 14px;
	}

	@media (max-width: 900px) {
		.upload-layout {
			grid-template-columns: 1fr;
			gap: 26px;
			padding-top: 14px;
		}

		.upload-intro p {
			max-width: 48ch;
		}
	}

	@media (max-width: 520px) {
		.dropzone {
			min-height: 160px;
			padding: 18px 15px;
			align-items: flex-start;
		}

		.form-foot {
			flex-direction: column-reverse;
			align-items: stretch;
		}

		.form-foot .btn {
			width: 100%;
		}
	}
</style>
