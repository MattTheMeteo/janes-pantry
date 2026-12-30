<script lang="ts">
	import { untrack } from 'svelte';
	import { afterNavigate, goto } from '$app/navigation';
	import RecipeDropzone from '#lib/components/RecipeDropzone.svelte';
	import { formatRecipeBox, RECIPE_BOXES } from '#lib/recipes';
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	let pendingJobs = $derived(
		data.jobCounts ? data.jobCounts.queued + data.jobCounts.processing : 0
	);
	let hasActiveFilter = $derived(Boolean(data.query || data.author || data.box || data.mealType));
	let boxChoices = $derived(data.boxes.length > 0 || data.box ? RECIPE_BOXES : []);
	let sectionHeading = $derived.by(() => {
		if (data.query) return 'Search results';
		if (data.mealType && data.box) return `${data.mealType} · ${formatRecipeBox(data.box)}`;
		if (data.mealType) return data.mealType;
		if (data.box) return formatRecipeBox(data.box);
		if (data.author) return `Recipes by ${data.author}`;
		return 'Recipe box';
	});
	let searchValue = $state(untrack(() => data.query));
	let searchFocused = false;
	let debounceTimer: ReturnType<typeof setTimeout> | undefined;

	$effect(() => {
		return () => clearTimeout(debounceTimer);
	});

	afterNavigate(({ type, to }) => {
		// Keep the input synced with the URL unless an older debounced goto
		// resolves while the user is still actively typing.
		if (searchFocused && type === 'goto') return;
		const nextQuery = (to?.url.searchParams.get('q') ?? '').trim();
		if (nextQuery !== searchValue) {
			searchValue = nextQuery;
		}
	});

	function buildFilterUrl(overrides: {
		q?: string;
		author?: string;
		box?: string;
		mealType?: string;
		page?: number;
	}): string {
		const q = (overrides.q ?? data.query).trim();
		const author = (overrides.author ?? data.author).trim();
		const box = (overrides.box ?? data.box).trim();
		const mealType = (overrides.mealType ?? data.mealType).trim();
		const page = overrides.page ?? 1;
		const params = new URLSearchParams();
		if (q) params.set('q', q);
		if (author) params.set('author', author);
		if (box) params.set('box', box);
		if (mealType) params.set('meal_type', mealType);
		if (page > 1) params.set('page', String(page));
		const qs = params.toString();
		return qs ? `/?${qs}` : '/';
	}

	function onSearchInput(event: Event) {
		const value = (event.currentTarget as HTMLInputElement).value;
		searchValue = value;
		clearTimeout(debounceTimer);
		debounceTimer = setTimeout(() => {
			debounceTimer = undefined;
			if (value.trim() === data.query) return;
			void goto(buildFilterUrl({ q: value, page: 1 }), {
				replace: true,
				reset: false
			});
		}, 240);
	}

	function onSearchSubmit() {
		clearTimeout(debounceTimer);
		debounceTimer = undefined;
	}

	function onSearchFocus() {
		searchFocused = true;
	}

	function onSearchBlur() {
		searchFocused = false;
	}

	function pickRandomRecipe() {
		if (data.recipes.length === 0) return;
		const chosen = data.recipes[Math.floor(Math.random() * data.recipes.length)];
		void goto(`/recipes/${chosen.id}`);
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

{#if !hasActiveFilter}
	<section class={{ hero: true, 'hero-public': !data.user }}>
		<div class="hero-copy">
			<h1>Livingston Family Recipes</h1>
			<p class="lede">These are recipes assembled from my grandmother's recipe box.</p>
			<div class="hero-actions">
				{#if data.user}
					<a class="btn secondary" href="/activity">View activity</a>
				{/if}
				{#if data.totalCount > 1}
					<button class="btn secondary" type="button" onclick={pickRandomRecipe}>
						Pick a recipe for me
					</button>
				{/if}
			</div>
			{#if data.user && pendingJobs > 0}
				<p class="pending-note">
					{pendingJobs} recipe{pendingJobs === 1 ? '' : 's'} waiting to be read.
				</p>
			{/if}
		</div>

		{#if data.user}
			<div class="hero-box">
				<RecipeDropzone variant="box" action="/upload" recipeCount={data.totalCount} />
			</div>
		{/if}
	</section>
{/if}

<section class="recipe-section" aria-label="Recipes">
	<div class="section-head">
		<div>
			<h2>{sectionHeading}</h2>
			<p>
				{#if data.query}
					{data.totalCount}
					{data.totalCount === 1 ? 'recipe matches' : 'recipes match'} “{data.query}”
					{#if data.author}by {data.author}{/if}
					{#if data.box}in {formatRecipeBox(data.box)}{/if}
					{#if data.mealType}· {data.mealType}{/if}
				{:else if data.totalCount}
					{data.totalCount} saved recipe{data.totalCount === 1 ? '' : 's'}
				{:else}
					Nothing tucked away yet.
				{/if}
			</p>
		</div>
		<form class="search" method="GET" action="/" onsubmit={onSearchSubmit}>
			{#if data.author}
				<input type="hidden" name="author" value={data.author} />
			{/if}
			{#if data.box}
				<input type="hidden" name="box" value={data.box} />
			{/if}
			{#if data.mealType}
				<input type="hidden" name="meal_type" value={data.mealType} />
			{/if}
			<span class="search-icon" aria-hidden="true">⌕</span>
			<input
				name="q"
				type="search"
				value={searchValue}
				oninput={onSearchInput}
				onfocus={onSearchFocus}
				onblur={onSearchBlur}
				placeholder="Search recipes or ingredients"
				aria-label="Search recipes or ingredients"
			/>
			<button class="search-submit" type="submit">Search</button>
		</form>
	</div>

	{#if
		boxChoices.length > 0 ||
		data.mealTypes.length > 0 ||
		data.mealType ||
		data.authors.length > 1 ||
		data.author
	}
		<div class="filter-bar">
			{#if boxChoices.length > 0}
				<nav class="filter-group" aria-label="Filter by recipe box">
					<a
						href={buildFilterUrl({ box: '', page: 1 })}
						class={{ 'filter-chip': true, active: !data.box }}
						aria-current={!data.box ? 'page' : undefined}
					>
						All boxes
					</a>
					{#each boxChoices as box (box)}
						<a
							href={buildFilterUrl({ box, page: 1 })}
							class={{ 'filter-chip': true, active: data.box === box }}
							aria-current={data.box === box ? 'page' : undefined}
						>
							<span class={{ 'box-dot': true, [box]: true }} aria-hidden="true"></span>
							{formatRecipeBox(box)}
						</a>
					{/each}
				</nav>
			{/if}

			{#if data.mealTypes.length > 0 || data.mealType}
				<nav class="filter-group" aria-label="Filter by meal type">
					<a
						href={buildFilterUrl({ mealType: '', page: 1 })}
						class={{ 'filter-chip': true, active: !data.mealType }}
						aria-current={!data.mealType ? 'page' : undefined}
					>
						All meal types
					</a>
					{#each data.mealTypes as mealType (mealType)}
						<a
							href={buildFilterUrl({ mealType, page: 1 })}
							class={{
								'filter-chip': true,
								active: data.mealType.toLowerCase() === mealType.toLowerCase()
							}}
							aria-current={
								data.mealType.toLowerCase() === mealType.toLowerCase() ? 'page' : undefined
							}
						>
							{mealType}
						</a>
					{/each}
				</nav>
			{/if}

			{#if data.authors.length > 1 || data.author}
				<nav class="filter-group" aria-label="Filter by recipe author">
					<a
						href={buildFilterUrl({ author: '', page: 1 })}
						class={{ 'filter-chip': true, active: !data.author }}
						aria-current={!data.author ? 'page' : undefined}
					>
						All cooks
					</a>
					{#each data.authors as author (author)}
						<a
							href={buildFilterUrl({ author, page: 1 })}
							class={{ 'filter-chip': true, active: data.author === author }}
							aria-current={data.author === author ? 'page' : undefined}
						>
							{author}
						</a>
					{/each}
				</nav>
			{/if}
		</div>
	{/if}

	{#if !hasActiveFilter && data.recipes.length === 0}
		<div class="empty-state">
			<h2>Recipe box is empty</h2>
			{#if data.user}
				<p>
					Upload a photo of a recipe card, clipping, or PDF. It will wait in the activity queue
					until it's read.
				</p>
				<a class="btn" href="/upload">Add the first recipe</a>
			{:else}
				<p>Recipes from Grandma's box are being added — check back soon.</p>
			{/if}
		</div>
	{:else if data.recipes.length === 0}
		<div class="empty-state">
			<h2>
				{#if data.query}
					No recipes found for “{data.query}”
				{:else}
					No recipes match these filters
				{/if}
			</h2>
			<p>Try an ingredient, a shorter recipe name, or clear your filters.</p>
			<a class="btn secondary" href="/">Clear filters</a>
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
						{#if recipe.box || recipe.meal_type}
							<div class="card-tags">
								{#if recipe.box}
									<span class={{ 'meta-tag': true, [`box-${recipe.box}`]: true }}>
										<span class={{ 'box-dot': true, [recipe.box]: true }} aria-hidden="true"></span>
										{formatRecipeBox(recipe.box)}
									</span>
								{/if}
								{#if recipe.meal_type}
									<span class="meta-tag">{recipe.meal_type}</span>
								{/if}
							</div>
						{/if}
						<h3>{recipe.title}</h3>
						{#if recipe.match_snippet}
							<p class="snippet">
								{#each snippetParts(recipe.match_snippet) as part, idx (idx)}
									{#if part.mark}<mark>{part.text}</mark>{:else}{part.text}{/if}
								{/each}
							</p>
						{:else}
							<p class="snippet">{previewText(recipe.preview) || 'No preview yet.'}</p>
						{/if}
						<div class="recipe-foot">
							<span class="recipe-author">By {recipe.author}</span>
							{#if data.user && recipe.source_filename}
								<span class="source-name">{recipe.source_filename}</span>
							{/if}
						</div>
					</div>
				</a>
			{/each}
		</div>
	{/if}

	{#if data.totalPages > 1}
		<nav class="pagination" aria-label="Recipe pages">
			{#if data.page > 1}
				<a class="page-link" href={buildFilterUrl({ page: data.page - 1 })} rel="prev">
					← Previous
				</a>
			{:else}
				<span class="page-link disabled" aria-disabled="true">← Previous</span>
			{/if}
			<span class="page-status">Page {data.page} of {data.totalPages}</span>
			{#if data.page < data.totalPages}
				<a class="page-link" href={buildFilterUrl({ page: data.page + 1 })} rel="next">Next →</a>
			{:else}
				<span class="page-link disabled" aria-disabled="true">Next →</span>
			{/if}
		</nav>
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

	.hero-public {
		grid-template-columns: minmax(0, 1fr);
		padding: 12px 0 32px;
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

	.recipe-section {
		padding-top: 8px;
	}

	.section-head {
		display: flex;
		align-items: end;
		justify-content: space-between;
		gap: 24px;
		margin-bottom: 18px;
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

	.filter-bar {
		display: grid;
		gap: 10px;
		margin-bottom: 20px;
	}

	.filter-group {
		display: flex;
		flex-wrap: wrap;
		gap: 8px;
	}

	.filter-chip {
		display: inline-flex;
		align-items: center;
		gap: 6px;
		min-height: 34px;
		padding: 4px 12px;
		border-radius: 999px;
		border: 1px solid var(--line-strong);
		background: var(--card);
		color: var(--ink-soft);
		font-size: 13px;
		font-weight: 600;
		text-decoration: none;
		transition:
			background 0.15s ease,
			border-color 0.15s ease,
			color 0.15s ease;
	}

	.filter-chip:hover {
		background: var(--lilac-soft);
		border-color: var(--violet);
	}

	.filter-chip.active {
		background: var(--plum);
		border-color: var(--plum);
		color: #fff9ff;
	}

	.box-dot {
		width: 8px;
		height: 8px;
		border-radius: 999px;
		flex: 0 0 auto;
	}

	.box-dot.brown {
		background: #8a5634;
	}

	.box-dot.green {
		background: #3f7d58;
	}

	.filter-chip.active .box-dot.brown {
		background: #e5b38d;
	}

	.filter-chip.active .box-dot.green {
		background: #9ce0b5;
	}

	.card-tags {
		display: flex;
		flex-wrap: wrap;
		gap: 6px;
	}

	.meta-tag {
		display: inline-flex;
		align-items: center;
		gap: 5px;
		padding: 2px 8px;
		border-radius: 999px;
		border: 1px solid var(--line);
		background: var(--lilac-soft);
		color: var(--ink-soft);
		font-size: 11px;
		font-weight: 700;
		line-height: 1.4;
	}

	.meta-tag.box-brown {
		background: #f8efe8;
		border-color: rgba(138, 86, 52, 0.28);
		color: #6b4125;
	}

	.meta-tag.box-green {
		background: var(--green-soft);
		border-color: rgba(63, 125, 88, 0.28);
		color: #2d5a41;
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

	.pagination {
		display: flex;
		align-items: center;
		justify-content: center;
		gap: 14px;
		margin-top: 30px;
		padding-top: 18px;
		border-top: 1px solid var(--line);
	}

	.page-link {
		display: inline-flex;
		align-items: center;
		justify-content: center;
		min-height: 40px;
		padding: 8px 14px;
		border: 1px solid var(--line-strong);
		border-radius: 4px;
		background: var(--card);
		color: var(--plum);
		font-size: 13px;
		font-weight: 700;
		text-decoration: none;
		transition:
			background 0.15s ease,
			border-color 0.15s ease;
	}

	a.page-link:hover {
		background: var(--lilac-soft);
		border-color: var(--violet);
	}

	.page-link.disabled {
		opacity: 0.5;
		color: var(--muted);
		cursor: default;
	}

	.page-status {
		font-size: 13px;
		font-weight: 600;
		color: var(--muted);
		white-space: nowrap;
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
	}
</style>
