<script lang="ts">
	import FlowerMark from '#lib/components/FlowerMark.svelte';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	let pendingJobs = $derived(data.jobCounts.queued + data.jobCounts.processing);

	let selectedFile = $state('');
	let dragging = $state(false);
	let notice = $state('');
	let dragDepth = 0;
	let fileInput = $state<HTMLInputElement>();

	function onFilesChange(event: Event) {
		const input = event.currentTarget as HTMLInputElement;
		selectedFile = input.files?.[0]?.name ?? '';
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
		if (fileInput) {
			const transfer = new DataTransfer();
			transfer.items.add(dropped[0]);
			fileInput.files = transfer.files;
		}
		selectedFile = dropped[0].name;
		notice = '';
	}

	function clearSelection() {
		if (fileInput) fileInput.value = '';
		selectedFile = '';
		notice = '';
	}

	function previewText(text: string): string {
		return text.replace(/\s*·\s*/g, ' / ');
	}

	function snippetParts(snippet: string): Array<{ text: string; mark: boolean }> {
		const parts: Array<{ text: string; mark: boolean }> = [];
		const marker = /«([^»]*)»/g;
		let lastIndex = 0;
		let match: RegExpExecArray | null;
		while ((match = marker.exec(snippet)) !== null) {
			if (match.index > lastIndex) {
				parts.push({ text: snippet.slice(lastIndex, match.index), mark: false });
			}
			parts.push({ text: match[1], mark: true });
			lastIndex = match.index + match[0].length;
		}
		if (lastIndex < snippet.length) {
			parts.push({ text: snippet.slice(lastIndex), mark: false });
		}
		return parts;
	}
</script>

<svelte:head>
	<title>Recipe box · Jane's Pantry</title>
</svelte:head>

{#if !data.query}
<section class="hero">
	<div class="hero-copy">
		<h1>Livingston Family Recipes</h1>
		<p class="lede">
			These are recipes assembled from my grandmother's recipe box.
		</p>
		<div class="hero-actions">
			<a class="btn secondary" href="/activity">View activity</a>
		</div>
		{#if pendingJobs > 0}
			<p class="pending-note">
				{pendingJobs} recipe{pendingJobs === 1 ? '' : 's'} waiting to be read.
			</p>
		{/if}
	</div>

	<div class="hero-box">
		<form
			class="recipe-box"
			method="POST"
			action="/upload"
			enctype="multipart/form-data"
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
					<small>{data.recipes.length} saved</small>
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
						accept=".jpg,.jpeg,.png,.webp,.bmp,.tif,.tiff,.heic,.heif,.pdf,image/*,application/pdf"
						required
						onchange={onFilesChange}
					/>
				</label>
				<div class="box-foot">
					<span
						class={{ 'box-note': true, error: notice !== '' }}
						role="status"
					>
						{notice || (selectedFile ? 'Ready to add' : 'One file at a time · up to 50 MB')}
					</span>
					<div class="box-actions">
						{#if selectedFile}
							<button class="box-clear" type="button" onclick={clearSelection}>Clear</button>
						{/if}
						<button class="box-submit" type="submit" disabled={!selectedFile}>
							Add to queue
						</button>
					</div>
				</div>
			</div>
		</form>
	</div>
</section>
{/if}

<section class="recipe-section" aria-label="Recipes">
	<div class="section-head">
		<div>
			<h2>{data.query ? 'Search results' : 'Recipe box'}</h2>
			<p>
				{#if data.query}
					{data.recipes.length}
					{data.recipes.length === 1 ? 'recipe matches' : 'recipes match'} “{data.query}”
				{:else if data.recipes.length}
					{data.recipes.length} saved recipe{data.recipes.length === 1 ? '' : 's'}
				{:else}
					Nothing tucked away yet.
				{/if}
			</p>
		</div>
		<form class="search" method="GET" action="/">
			<span class="search-icon" aria-hidden="true">⌕</span>
			<input
				name="q"
				type="search"
				value={data.query}
				placeholder="Search recipes or ingredients"
				aria-label="Search recipes or ingredients"
			/>
			<button class="search-submit" type="submit">Search</button>
		</form>
	</div>

	{#if !data.query && data.recipes.length === 0}
		<div class="empty-state">
			<h2>Recipe box is empty</h2>
			<p>
				Upload a photo of a recipe card, clipping, or PDF. It will wait in the activity
				queue until it's read.
			</p>
			<a class="btn" href="/upload">Add the first recipe</a>
		</div>
	{:else if data.query && data.recipes.length === 0}
		<div class="empty-state">
			<h2>No recipes found for “{data.query}”</h2>
			<p>Try an ingredient or a shorter recipe name.</p>
			<a class="btn secondary" href="/">Clear search</a>
		</div>
	{:else}
		<div class="recipe-grid">
			{#each data.recipes as recipe (recipe.id)}
				<a class="recipe-card" href={`/recipes/${recipe.id}`}>
					<div class="recipe-image">
						<img
							src={recipe.has_original ? `/api/recipes/${recipe.id}/image` : '/sample-card.jpg'}
							alt={`${recipe.title} recipe card`}
							loading="lazy"
						/>
					</div>
					<div class="recipe-copy">
						<h3>{recipe.title}</h3>
						{#if recipe.match_snippet}
							<p class="snippet">
								{#each snippetParts(recipe.match_snippet) as part}{#if part.mark}<mark>{part.text}</mark>{:else}{part.text}{/if}{/each}
							</p>
						{:else}
							<p class="snippet">{previewText(recipe.preview) || 'No preview yet.'}</p>
						{/if}
						<div class="recipe-foot">
							<span class="recipe-author">By {recipe.author}</span>
							<span class="source-name">{recipe.source_filename}</span>
						</div>
					</div>
				</a>
			{/each}
		</div>
	{/if}
</section>

<style>
	.hero {
		display: grid;
		grid-template-columns: minmax(0, 1.08fr) minmax(320px, 0.92fr);
		gap: 44px;
		align-items: center;
		padding: 18px 0 42px;
	}

	h1 {
		font-family: var(--display);
		font-size: clamp(42px, 5.1vw, 66px);
		line-height: 1;
		letter-spacing: -0.035em;
		font-weight: 500;
		margin: 0 0 18px;
		color: var(--ink);
	}

	.lede {
		font-size: 17px;
		line-height: 1.6;
		color: var(--ink-soft);
		max-width: 42ch;
		margin: 0 0 24px;
	}

	.hero-actions {
		display: flex;
		gap: 12px;
		flex-wrap: wrap;
	}

	.pending-note {
		margin: 14px 0 0;
		font-size: 13px;
		color: var(--violet);
		font-weight: 600;
	}

	.hero-box {
		display: flex;
		align-items: center;
		justify-content: center;
		min-height: 340px;
	}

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

	.dropzone input {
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

	.recipe-section {
		padding-top: 8px;
	}

	.section-head {
		display: flex;
		align-items: end;
		justify-content: space-between;
		gap: 24px;
		margin-bottom: 22px;
		padding-bottom: 14px;
		border-bottom: 1px solid var(--line-strong);
	}

	.section-head h2 {
		font-family: var(--display);
		font-size: 34px;
		font-weight: 500;
		letter-spacing: -0.025em;
		margin: 0 0 4px;
	}

	.section-head p {
		margin: 0;
		color: var(--muted);
		font-size: 13px;
	}

	.search {
		display: flex;
		align-items: center;
		gap: 8px;
		flex: 0 1 360px;
		min-width: 0;
		padding: 2px 0;
		border-bottom: 1px solid var(--line-strong);
		color: var(--muted);
		font-size: 14px;
		border-radius: 2px;
	}

	.search input {
		flex: 1;
		min-width: 0;
		min-height: 40px;
		border: 0;
		background: transparent;
		outline: none;
		color: var(--ink);
		padding: 4px 0;
	}

	.search input::placeholder {
		color: var(--muted);
	}

	.search-submit {
		appearance: none;
		border: 0;
		border-left: 1px solid var(--line);
		background: transparent;
		min-height: 40px;
		padding: 4px 2px 4px 10px;
		color: var(--violet);
		font-size: 13px;
		font-weight: 700;
		cursor: pointer;
	}

	.search-submit:hover {
		color: var(--plum);
	}

	.search:focus-within {
		border-bottom-color: var(--violet);
		outline: 3px solid var(--violet-bright);
		outline-offset: 4px;
	}

	.recipe-grid {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(280px, 360px));
		gap: 24px;
	}

	.recipe-card {
		display: flex;
		flex-direction: column;
		background: var(--card);
		border: 1px solid var(--line-strong);
		border-top: 4px solid var(--violet);
		border-radius: 3px;
		box-shadow: 5px 5px 0 var(--lilac);
		text-decoration: none;
		color: var(--ink);
		overflow: hidden;
		transition:
			box-shadow 0.15s ease,
			border-color 0.15s ease;
	}

	.recipe-card:hover {
		box-shadow: 7px 7px 0 var(--petal);
		border-color: var(--violet);
	}

	.recipe-image {
		margin: 12px 12px 0;
		border: 1px solid rgba(68, 42, 98, 0.14);
		background: var(--lilac-soft);
		height: 170px;
		overflow: hidden;
	}

	.recipe-image img {
		width: 100%;
		height: 100%;
		object-fit: cover;
		display: block;
		filter: saturate(0.86) sepia(0.04);
	}

	.recipe-copy {
		padding: 15px 16px 17px;
		display: flex;
		flex-direction: column;
		gap: 9px;
		flex: 1;
	}

	.recipe-copy h3 {
		margin: 0;
		font-family: var(--display);
		font-size: 22px;
		line-height: 1.13;
		font-weight: 500;
		letter-spacing: -0.015em;
	}

	.snippet {
		margin: 0;
		color: var(--muted);
		font-size: 14px;
		line-height: 1.55;
		flex: 1;
		display: -webkit-box;
		-webkit-line-clamp: 3;
		line-clamp: 3;
		-webkit-box-orient: vertical;
		overflow: hidden;
	}

	.snippet mark {
		background: var(--petal);
		color: var(--ink);
		padding: 0 2px;
		border-radius: 2px;
	}

	.recipe-foot {
		display: flex;
		justify-content: space-between;
		gap: 10px;
		padding-top: 10px;
		border-top: 1px solid var(--line);
		font-size: 12px;
		color: var(--muted);
	}

	.recipe-author,
	.source-name {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.recipe-author {
		color: var(--ink-soft);
		font-weight: 700;
	}

	@media (max-width: 960px) {
		.hero {
			grid-template-columns: 1fr;
			gap: 24px;
			padding: 4px 0 26px;
		}

		.hero-box {
			min-height: 0;
			order: 2;
		}

		.recipe-grid {
			grid-template-columns: 1fr;
		}

		.section-head {
			align-items: start;
			flex-direction: column;
			gap: 12px;
		}

		.search {
			width: 100%;
			flex-basis: 100%;
		}
	}

	@media (max-width: 540px) {
		.hero {
			gap: 18px;
			padding: 2px 0 22px;
		}

		h1 {
			font-size: 37px;
		}

		.lede {
			font-size: 16px;
			margin-bottom: 18px;
		}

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

		.dropzone {
			gap: 10px;
			min-height: 108px;
			padding: 13px 12px;
		}

		.drop-mark {
			width: 40px;
			height: 40px;
		}

		.drop-copy strong {
			font-size: 18px;
		}

		.drop-copy span {
			font-size: 12px;
		}
	}
</style>
