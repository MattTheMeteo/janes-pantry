<script lang="ts">
	import { enhance } from '$app/forms';
	import FlowerMark from '#lib/components/FlowerMark.svelte';

	const ACCEPT_ATTRIBUTE =
		'.jpg,.jpeg,.png,.webp,.heic,.heif,.tif,.tiff,.bmp,.pdf,image/jpeg,image/png,image/webp,image/heic,image/heif,image/tiff,image/bmp,application/pdf';
	const ALLOWED_EXTENSIONS = [
		'.jpg',
		'.jpeg',
		'.png',
		'.webp',
		'.heic',
		'.heif',
		'.tif',
		'.tiff',
		'.bmp',
		'.pdf'
	];

	let {
		variant = 'box',
		action = '/upload',
		recipeCount = 0,
		maxBytes = 25 * 1024 * 1024,
		showServerErrors = variant !== 'panel'
	}: {
		variant?: 'box' | 'panel';
		action?: string;
		recipeCount?: number;
		maxBytes?: number;
		showServerErrors?: boolean;
	} = $props();

	let selectedFile = $state('');
	let dragging = $state(false);
	let notice = $state('');
	let submitting = $state(false);
	let dragDepth = 0;
	let fileInput = $state<HTMLInputElement>();

	function formatMb(bytes: number) {
		const mb = bytes / (1024 * 1024);
		return Number.isInteger(mb) ? `${mb}` : mb.toFixed(1);
	}

	const maxMb = $derived(formatMb(maxBytes));

	function validateFile(file: File): string {
		if (file.size === 0) {
			return 'That file is empty. Choose a non-empty photo or PDF.';
		}
		if (file.size > maxBytes) {
			return `${file.name} is too large. Please choose a file under ${maxMb} MB.`;
		}
		const name = file.name.toLowerCase();
		const dot = name.lastIndexOf('.');
		const extension = dot >= 0 ? name.slice(dot) : '';
		if (!ALLOWED_EXTENSIONS.includes(extension)) {
			return 'Unsupported file type. Choose a JPG, PNG, WebP, HEIC, HEIF, TIFF, BMP, or PDF.';
		}
		return '';
	}

	function onFilesChange(event: Event) {
		const input = event.currentTarget as HTMLInputElement;
		const file = input.files?.[0];
		if (!file) {
			selectedFile = '';
			notice = '';
			return;
		}
		const error = validateFile(file);
		if (error) {
			input.value = '';
			selectedFile = '';
			notice = error;
			return;
		}
		selectedFile = file.name;
		notice = '';
	}

	function onDragEnter(event: DragEvent) {
		event.preventDefault();
		dragDepth += 1;
		dragging = true;
	}

	function onDragOver(event: DragEvent) {
		event.preventDefault();
		if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy';
		dragging = true;
	}

	function onDragLeave() {
		dragDepth = Math.max(0, dragDepth - 1);
		dragging = dragDepth > 0;
	}

	function onDrop(event: DragEvent) {
		event.preventDefault();
		dragDepth = 0;
		dragging = false;
		const dropped = event.dataTransfer?.files;
		if (!dropped || dropped.length === 0) return;
		if (dropped.length > 1) {
			if (fileInput) fileInput.value = '';
			selectedFile = '';
			notice = 'One file at a time, please.';
			return;
		}
		const file = dropped[0];
		const error = validateFile(file);
		if (error) {
			if (fileInput) fileInput.value = '';
			selectedFile = '';
			notice = error;
			return;
		}
		if (fileInput) {
			const transfer = new DataTransfer();
			transfer.items.add(file);
			fileInput.files = transfer.files;
		}
		selectedFile = file.name;
		notice = '';
	}

	function clearSelection() {
		if (fileInput) fileInput.value = '';
		selectedFile = '';
		notice = '';
	}
</script>

{#if variant === 'box'}
	<form
		class="recipe-box"
		method="POST"
		{action}
		enctype="multipart/form-data"
		{@attach enhance(({ cancel }) => {
			const file = fileInput?.files?.[0];
			const error = file ? validateFile(file) : '';
			if (error) {
				if (fileInput) fileInput.value = '';
				selectedFile = '';
				notice = error;
				cancel();
				return;
			}
			submitting = true;
			notice = '';
			return async ({ result, update }) => {
				submitting = false;
				if (result.type === 'failure' && typeof result.data?.error === 'string') {
					if (showServerErrors) notice = result.data.error;
				} else if (result.type === 'error') {
					if (showServerErrors) notice = 'Upload failed. Please try again.';
				}
				await update();
			};
		})}
	>
		<div class="box-cards" aria-hidden="true">
			<span class="box-card back"></span>
			<span class="box-card mid"></span>
			<span class="box-card tab">Recipes</span>
		</div>
		<div class="box-body">
			<div class="box-plate">
				<FlowerMark size={22} />
				<span>Recipe box</span>
				<small>{recipeCount} saved</small>
			</div>
			<label
				class={{ dropzone: true, dragging, chosen: selectedFile !== '' }}
				ondragenter={onDragEnter}
				ondragover={onDragOver}
				ondragleave={onDragLeave}
				ondrop={onDrop}
			>
				<span class="drop-mark" aria-hidden="true">
					{#if selectedFile}✓{:else}<FlowerMark size={26} />{/if}
				</span>
				<span class="drop-copy">
					{#if selectedFile}
						<strong>{selectedFile}</strong>
						<span>Ready for the queue. Drop another file to replace it.</span>
					{:else if dragging}
						<strong>Let it drop into the box</strong>
						<span>We'll add it to the reading queue.</span>
					{:else}
						<strong>Drag a recipe card here</strong>
						<span>or click to choose a photo or PDF</span>
					{/if}
				</span>
				<input
					bind:this={fileInput}
					type="file"
					name="file"
					accept={ACCEPT_ATTRIBUTE}
					required
					onchange={onFilesChange}
				/>
			</label>
			<div class="box-foot">
				<span class={{ 'box-note': true, error: notice !== '' }} role="status">
					{notice || (selectedFile ? 'Ready to add' : `One file at a time · up to ${maxMb} MB`)}
				</span>
				<div class="box-actions">
					{#if selectedFile && !submitting}
						<button class="box-clear" type="button" onclick={clearSelection}>Clear</button>
					{/if}
					<button class="box-submit" type="submit" disabled={!selectedFile || submitting}>
						{submitting ? 'Uploading…' : 'Add to queue'}
					</button>
				</div>
			</div>
		</div>
	</form>
{:else}
	<form
		class="upload-form"
		method="POST"
		{action}
		enctype="multipart/form-data"
		{@attach enhance(({ cancel }) => {
			const file = fileInput?.files?.[0];
			const error = file ? validateFile(file) : '';
			if (error) {
				if (fileInput) fileInput.value = '';
				selectedFile = '';
				notice = error;
				cancel();
				return;
			}
			submitting = true;
			notice = '';
			return async ({ result, update }) => {
				submitting = false;
				if (result.type === 'failure' && typeof result.data?.error === 'string') {
					if (showServerErrors) notice = result.data.error;
				} else if (result.type === 'error') {
					if (showServerErrors) notice = 'Upload failed. Please try again.';
				}
				await update();
			};
		})}
	>
		{#if notice}
			<div class="notice" role="alert">{notice}</div>
		{/if}

		<label
			class={{ 'panel-dropzone': true, dragging, chosen: selectedFile !== '' }}
			ondragenter={onDragEnter}
			ondragover={onDragOver}
			ondragleave={onDragLeave}
			ondrop={onDrop}
		>
			<span class="drop-icon" aria-hidden="true">{selectedFile ? '✓' : '+'}</span>
			<span class="panel-drop-copy">
				{#if selectedFile}
					<strong>{selectedFile}</strong>
					<span>Ready to upload. Drop another file to replace it.</span>
				{:else}
					<strong>Choose one recipe photo or PDF</strong>
					<span>
						JPG, PNG, HEIC, TIFF, WebP, BMP, or PDF. One file at a time, up to {maxMb} MB.
					</span>
				{/if}
			</span>
			<input
				bind:this={fileInput}
				type="file"
				name="file"
				accept={ACCEPT_ATTRIBUTE}
				required
				onchange={onFilesChange}
			/>
		</label>

		{#if selectedFile}
			<div class="selected-file">
				<div>
					<span>Selected file</span>
					<strong>{selectedFile}</strong>
				</div>
				{#if !submitting}
					<button class="panel-clear" type="button" onclick={clearSelection}>Clear</button>
				{/if}
			</div>
		{/if}

		<div class="form-foot">
			<a class="btn secondary" href="/">Cancel</a>
			<button class="btn" type="submit" disabled={!selectedFile || submitting}>
				{submitting ? 'Uploading…' : 'Add to queue'}
			</button>
		</div>
	</form>
{/if}

<style>
	/* Box variant (Homepage) */
	.recipe-box {
		width: min(100%, 430px);
		margin: 0;
	}

	.box-cards {
		position: relative;
		height: 34px;
	}

	.box-card {
		position: absolute;
		display: block;
		border: 1px solid var(--line-strong);
		border-bottom: 0;
		border-radius: 3px 3px 0 0;
	}

	.box-card.back {
		left: 9%;
		bottom: -20px;
		width: 64%;
		height: 56px;
		background: #efe4f8;
		transform: rotate(-2.6deg);
		transform-origin: bottom center;
	}

	.box-card.mid {
		right: 8%;
		bottom: -18px;
		width: 68%;
		height: 54px;
		background: #fbf5ff;
		transform: rotate(1.8deg);
		transform-origin: bottom center;
	}

	.box-card.tab {
		left: 32%;
		bottom: -18px;
		width: 36%;
		height: 50px;
		padding-top: 6px;
		background: var(--petal);
		border-color: rgba(110, 72, 161, 0.28);
		text-align: center;
		font-family: var(--display);
		font-size: 13px;
		line-height: 1;
		color: var(--plum);
		z-index: 1;
	}

	.box-body {
		position: relative;
		z-index: 2;
		display: grid;
		gap: 12px;
		padding: 16px;
		background: linear-gradient(180deg, #523074 0%, #41235e 100%);
		border: 1px solid #2f1a47;
		border-top: 6px solid #6d4794;
		border-radius: 5px 5px 9px 9px;
		box-shadow:
			8px 8px 0 var(--lilac),
			inset 0 1px 0 rgba(255, 255, 255, 0.18);
		color: #f8f1ff;
	}

	.box-plate {
		display: flex;
		align-items: center;
		gap: 8px;
		padding: 7px 11px;
		background: #fffafc;
		border-radius: 3px;
		box-shadow: 0 2px 0 rgba(26, 12, 42, 0.35);
		color: var(--plum);
		font-family: var(--display);
		font-size: 17px;
		font-weight: 500;
		line-height: 1.2;
	}

	.box-plate small {
		margin-left: auto;
		font-family: 'Karla', ui-sans-serif, system-ui, sans-serif;
		font-size: 12px;
		font-weight: 700;
		color: var(--muted);
		white-space: nowrap;
	}

	.dropzone {
		position: relative;
		display: flex;
		align-items: center;
		gap: 13px;
		min-height: 150px;
		padding: 18px 16px;
		background: #fffafc;
		border: 1.5px dashed rgba(110, 72, 161, 0.55);
		border-radius: 4px;
		color: var(--ink);
		cursor: pointer;
		transition:
			background 0.15s ease,
			border-color 0.15s ease,
			transform 0.15s ease;
	}

	.dropzone:hover,
	.dropzone:focus-within,
	.dropzone.dragging,
	.dropzone.chosen {
		border-color: var(--violet);
		background: #f8efff;
	}

	.dropzone.dragging {
		border-style: solid;
		transform: translateY(2px);
	}

	.dropzone:focus-within {
		outline: 3px solid #f3dff1;
		outline-offset: 3px;
	}

	.dropzone input,
	.panel-dropzone input {
		position: absolute;
		inset: 0;
		width: 100%;
		height: 100%;
		opacity: 0;
		cursor: pointer;
	}

	.drop-mark {
		width: 48px;
		height: 48px;
		flex: 0 0 auto;
		display: grid;
		place-items: center;
		border-radius: 50%;
		background: var(--lilac-soft);
		color: var(--violet);
	}

	.dropzone.chosen .drop-mark {
		background: var(--green-soft);
		color: var(--green);
		font-size: 22px;
		font-weight: 700;
	}

	.drop-copy {
		display: grid;
		gap: 4px;
		min-width: 0;
	}

	.drop-copy strong {
		font-family: var(--display);
		font-size: 20px;
		font-weight: 500;
		line-height: 1.2;
		overflow-wrap: anywhere;
	}

	.drop-copy span {
		font-size: 13px;
		line-height: 1.45;
		color: var(--muted);
	}

	.box-foot {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 8px 10px;
		flex-wrap: wrap;
	}

	.box-note {
		font-size: 12px;
		line-height: 1.4;
		color: #e4d5f2;
	}

	.box-note.error {
		color: #ffd2d9;
		font-weight: 700;
	}

	.box-actions {
		display: flex;
		align-items: center;
		gap: 8px;
		margin-left: auto;
	}

	.box-clear {
		min-height: 40px;
		border: 0;
		background: transparent;
		color: #eadcf6;
		font-size: 12px;
		font-weight: 700;
		text-decoration: underline;
		padding: 4px 6px;
		cursor: pointer;
	}

	.box-clear:hover {
		color: #fff;
	}

	.box-submit {
		min-height: 40px;
		padding: 8px 12px;
		border: 1px solid #f3e6fc;
		border-radius: 4px;
		background: #fffafc;
		color: var(--plum);
		font-size: 13px;
		font-weight: 700;
		line-height: 1.2;
		box-shadow: 3px 3px 0 rgba(24, 10, 38, 0.3);
		cursor: pointer;
		transition:
			background 0.15s ease,
			transform 0.15s ease;
	}

	.box-submit:hover:not(:disabled) {
		background: #f5e9ff;
		transform: translate(-1px, -1px);
	}

	.box-submit:disabled {
		opacity: 0.55;
		cursor: not-allowed;
		box-shadow: none;
	}

	.box-clear:focus-visible,
	.box-submit:focus-visible {
		outline-color: #f3dff1;
	}

	/* Panel variant (/upload) */
	.upload-form {
		display: grid;
		gap: 18px;
		position: relative;
		z-index: 1;
	}

	.panel-dropzone {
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

	.panel-dropzone:hover,
	.panel-dropzone:focus-within,
	.panel-dropzone.dragging,
	.panel-dropzone.chosen {
		border-color: var(--violet);
		background: #f6ecff;
	}

	.panel-dropzone:focus-within {
		outline: 3px solid var(--violet-bright);
		outline-offset: 3px;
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

	.panel-dropzone.chosen .drop-icon {
		background: var(--green-soft);
		color: var(--green);
		font-size: 22px;
		font-weight: 700;
	}

	.panel-drop-copy strong {
		display: block;
		font-family: var(--display);
		font-size: 20px;
		font-weight: 500;
		line-height: 1.2;
		margin-bottom: 5px;
		overflow-wrap: anywhere;
	}

	.panel-drop-copy span {
		display: block;
		font-size: 13px;
		color: var(--muted);
		line-height: 1.5;
	}

	.selected-file {
		padding: 12px 14px;
		background: var(--lilac-soft);
		border-left: 3px solid var(--violet);
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 12px;
		font-size: 13px;
	}

	.selected-file span {
		display: block;
		color: var(--muted);
	}

	.selected-file strong {
		font-weight: 600;
		word-break: break-word;
	}

	.panel-clear {
		min-height: 36px;
		border: 0;
		background: transparent;
		color: var(--plum);
		font-size: 12px;
		font-weight: 700;
		text-decoration: underline;
		cursor: pointer;
	}

	.form-foot {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 14px;
	}

	@media (max-width: 540px) {
		.box-cards {
			height: 26px;
		}

		.box-card.back,
		.box-card.mid {
			height: 48px;
		}

		.box-card.tab {
			height: 44px;
			padding-top: 5px;
			font-size: 12px;
		}

		.box-body {
			gap: 10px;
			padding: 12px;
		}

		.box-plate {
			padding: 6px 9px;
			font-size: 16px;
		}

		.panel-dropzone {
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
