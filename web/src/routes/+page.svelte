<script lang="ts">
	import VioletGarden from '#lib/components/VioletGarden.svelte';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	let featured = $derived(data.featured);
	let pendingJobs = $derived(data.jobCounts.queued + data.jobCounts.processing);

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
		<h1>Grandma's recipes,<br />kept close.</h1>
		<p class="lede">
			The family recipe box, gathered in one place. Add a photo of a card or clipping, and
			our reader will turn it into text.
		</p>
		<div class="hero-actions">
			<a class="btn" href="/upload">Add a recipe</a>
			<a class="btn secondary" href="/activity">View activity</a>
		</div>
		{#if pendingJobs > 0}
			<p class="pending-note">
				{pendingJobs} recipe{pendingJobs === 1 ? '' : 's'} waiting to be read.
			</p>
		{/if}
	</div>

	<div class="hero-scene">
		<div class="specimen-sheet">
			<div class="specimen-label">
				<span>Pressed violet</span>
				<span>from Grandma's garden</span>
			</div>
			<VioletGarden />
		</div>
		<a
			class="hero-card"
			href={featured ? `/recipes/${featured.id}` : '/upload'}
			aria-label={featured ? `Open ${featured.title}` : 'Add a recipe'}
		>
			<img
				src={featured?.has_original ? `/api/recipes/${featured.id}/image` : '/sample-card.jpg'}
				alt={featured ? `${featured.title} recipe card` : 'Sample recipe card'}
			/>
			<span>{featured?.title ?? 'Your first recipe'}</span>
		</a>
	</div>
</section>
{/if}

<section class="recipe-section" aria-label="Recipes">
	<div class="section-head">
		<div>
			<h2>{data.query ? 'Search results' : 'The recipe box'}</h2>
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
			<h2>The recipe box is empty</h2>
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

	.hero-scene {
		position: relative;
		min-height: 390px;
		display: flex;
		align-items: center;
		justify-content: center;
	}

	.specimen-sheet {
		width: min(330px, 74%);
		padding: 13px 17px 12px;
		background: #fffafc;
		border: 1px solid var(--line-strong);
		outline: 1px solid rgba(110, 72, 161, 0.14);
		outline-offset: 5px;
		transform: rotate(-1.6deg);
		display: grid;
		gap: 5px;
	}

	.specimen-label {
		display: flex;
		flex-wrap: wrap;
		justify-content: space-between;
		gap: 2px 12px;
		padding-bottom: 5px;
		border-bottom: 1px solid var(--line);
		font-size: 12px;
		line-height: 1.4;
		color: var(--muted);
	}

	.specimen-label span:first-child {
		color: var(--ink);
		font-weight: 700;
	}

	.specimen-sheet :global(svg) {
		width: 100%;
		height: auto;
		max-height: 300px;
		display: block;
	}

	.hero-card {
		position: absolute;
		right: 1%;
		bottom: 0;
		width: min(210px, 43%);
		padding: 9px 9px 11px;
		background: var(--card);
		border: 1px solid var(--line-strong);
		border-top: 3px solid var(--violet);
		border-radius: 3px;
		box-shadow: 5px 5px 0 var(--lilac);
		transform: rotate(2.2deg);
		text-decoration: none;
		color: var(--ink);
	}

	.hero-card img {
		display: block;
		width: 100%;
		aspect-ratio: 4 / 3;
		object-fit: cover;
		border: 1px solid rgba(68, 42, 98, 0.12);
		filter: saturate(0.86) sepia(0.06);
	}

	.hero-card span {
		display: block;
		padding-top: 8px;
		font-family: var(--display);
		font-size: 16px;
		font-weight: 500;
		line-height: 1.2;
		text-align: center;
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

	.source-name {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	@media (max-width: 960px) {
		.hero {
			grid-template-columns: 1fr;
			gap: 16px;
			padding: 4px 0 26px;
		}

		.hero-scene {
			min-height: 260px;
			order: 2;
		}

		.specimen-sheet {
			width: min(280px, 68%);
		}

		.specimen-sheet :global(svg) {
			max-height: 230px;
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
			padding: 2px 0 22px;
		}

		h1 {
			font-size: 37px;
		}

		.lede {
			font-size: 16px;
		}

		.hero-scene {
			display: none;
		}
	}
</style>
