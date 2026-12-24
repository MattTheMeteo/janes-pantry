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

<section class="hero">
	<div class="hero-copy">
		<h1>Grandma's recipes,<br />kept close.</h1>
		<p class="lede">
			The family recipe box, gathered in one place. Add a photo of a card or clipping, and
			the local AI model will read it for you.
		</p>
		<div class="hero-actions">
			<a class="btn" href="/upload">Add a recipe</a>
			<a class="btn secondary" href="/activity">View activity</a>
		</div>
		{#if pendingJobs > 0}
			<p class="pending-note">
				{pendingJobs} recipe{pendingJobs === 1 ? '' : 's'} waiting to be read by the local AI model.
			</p>
		{/if}
	</div>

	<div class="hero-scene">
		<VioletGarden />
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
				placeholder="Search recipes and ingredients"
				aria-label="Search recipes and ingredients"
			/>
			<button class="search-submit" type="submit">Search</button>
		</form>
	</div>

	{#if !data.query && data.recipes.length === 0}
		<div class="empty-state">
			<h2>The recipe box is empty</h2>
			<p>
				Upload a photo of a recipe card, clipping, or PDF. It will wait in the activity
				queue until the local AI model reads it.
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
						<div class="recipe-heading">
							<h3>{recipe.title}</h3>
							<span class="status-pill ready">Ready</span>
						</div>
						{#if recipe.match_snippet}
							<p class="snippet">
								{#each snippetParts(recipe.match_snippet) as part}{#if part.mark}<mark>{part.text}</mark>{:else}{part.text}{/if}{/each}
							</p>
						{:else}
							<p class="snippet">{previewText(recipe.preview) || 'No preview yet.'}</p>
						{/if}
						<div class="recipe-foot">
							<span class="source-name">{recipe.source_filename}</span>
							<span class="open-label">Open recipe</span>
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
		grid-template-columns: minmax(0, 1.02fr) minmax(360px, 0.98fr);
		gap: 52px;
		align-items: center;
		padding: 26px 0 58px;
	}

	h1 {
		font-family: var(--display);
		font-size: clamp(46px, 6.2vw, 82px);
		line-height: 0.98;
		letter-spacing: -0.04em;
		font-weight: 500;
		margin: 0 0 24px;
		color: var(--ink);
	}

	.lede {
		font-size: 18px;
		line-height: 1.65;
		color: var(--ink-soft);
		max-width: 44ch;
		margin: 0 0 30px;
	}

	.hero-actions {
		display: flex;
		gap: 12px;
		flex-wrap: wrap;
	}

	.pending-note {
		margin: 16px 0 0;
		font-size: 13px;
		color: var(--violet);
		font-weight: 600;
	}

	.hero-scene {
		position: relative;
		min-height: 520px;
		display: grid;
		place-items: center;
	}

	.hero-scene > :global(svg) {
		width: min(100%, 520px);
		height: auto;
		display: block;
	}

	.hero-card {
		position: absolute;
		right: 6%;
		bottom: 7%;
		width: min(250px, 48%);
		padding: 11px 11px 13px;
		background: var(--card);
		border: 1px solid var(--line-strong);
		border-radius: 3px;
		box-shadow: 7px 7px 0 rgba(110, 72, 161, 0.2);
		transform: rotate(3.2deg);
		text-decoration: none;
		color: var(--ink);
	}

	.hero-card::before {
		content: '';
		position: absolute;
		top: -8px;
		left: 28px;
		width: 58px;
		height: 17px;
		background: rgba(211, 170, 92, 0.52);
		transform: rotate(-4deg);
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
		padding-top: 10px;
		font-family: var(--display);
		font-size: 19px;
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
		min-width: 230px;
		padding: 8px 2px;
		border-bottom: 1px solid var(--line-strong);
		color: var(--muted);
		font-size: 14px;
	}

	.search input {
		border: 0;
		background: transparent;
		outline: none;
		width: 100%;
		color: var(--ink);
		padding: 2px 0;
	}

	.search input::placeholder {
		color: var(--muted);
	}

	.search-submit {
		border: 0;
		border-left: 1px solid var(--line);
		background: transparent;
		padding: 2px 0 2px 10px;
		color: var(--violet);
		font-size: 12px;
		font-weight: 700;
		cursor: pointer;
	}

	.search-submit:hover {
		color: var(--plum);
	}

	.search:focus-within {
		border-bottom-color: var(--violet);
	}

	.recipe-grid {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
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

	.recipe-heading {
		display: flex;
		align-items: start;
		justify-content: space-between;
		gap: 12px;
	}

	.recipe-heading h3 {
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
		font-size: 13px;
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
		font-size: 11px;
		color: var(--muted);
	}

	.source-name {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.open-label {
		color: var(--violet);
		font-weight: 700;
		white-space: nowrap;
	}

	@media (max-width: 960px) {
		.hero {
			grid-template-columns: 1fr;
			gap: 24px;
			padding-top: 12px;
		}

		.hero-scene {
			min-height: 440px;
			order: 2;
		}

		.recipe-grid {
			grid-template-columns: 1fr;
		}

		.section-head {
			align-items: start;
			flex-direction: column;
			gap: 14px;
		}

		.search {
			width: 100%;
		}
	}

	@media (max-width: 540px) {
		h1 {
			font-size: 43px;
		}

		.hero-scene {
			min-height: 370px;
		}

		.hero-card {
			width: 47%;
			right: 4%;
			bottom: 4%;
		}

		.hero-card span {
			font-size: 16px;
		}
	}
</style>
