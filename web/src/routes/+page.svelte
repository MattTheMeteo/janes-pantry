<script lang="ts">
	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
	let query = $state('');

	let filteredRecipes = $derived.by(() => {
		const q = query.trim().toLowerCase();
		if (!q) return data.recipes;
		return data.recipes.filter((recipe) =>
			[recipe.title, recipe.preview, recipe.source_filename]
				.join(' ')
				.toLowerCase()
				.includes(q)
		);
	});

	let pendingJobs = $derived(data.jobCounts.queued + data.jobCounts.processing);
</script>

<svelte:head>
	<title>Recipe box · Jane's Pantry</title>
</svelte:head>

<section class="hero">
	<div class="hero-copy">
		<div class="eyebrow">A recipe box for the cards you already love</div>
		<h1>Turn old recipe cards into <em>something you can search.</em></h1>
		<p class="lede">
			Add a card, a clipping, or a whole folder of photos. Jane's Pantry reads them on our
			home computer and keeps every recipe neatly in one place.
		</p>
		<div class="hero-actions">
			<a class="btn" href="/upload">↑ Add a recipe card</a>
			<a class="btn secondary" href="/activity">
				View activity{pendingJobs > 0 ? ` (${pendingJobs})` : ''}
			</a>
		</div>
		<div class="formats">
			<span>JPG</span><span>PNG</span><span>HEIC</span><span>PDF</span><span>Batch uploads</span>
		</div>
	</div>

	<div class="stack" aria-hidden="true">
		<div class="paper back-one"></div>
		<div class="paper back-two"></div>
		<div class="paper front">
			<span class="tape"></span>
			<img src="/sample-card.jpg" alt="" />
			<div class="paper-title">Grandma's Cornbread</div>
		</div>
		<div class="stack-badge">
			<span class="dot"></span>
			<div>
				<strong>{data.recipes.length} recipe{data.recipes.length === 1 ? '' : 's'}</strong>
				<span>{pendingJobs > 0 ? `${pendingJobs} waiting to be read` : 'All caught up'}</span>
			</div>
		</div>
	</div>
</section>

<section class="recipe-section" aria-label="Recipes">
	<div class="section-head">
		<div>
			<h2 class="serif">{query ? 'Search results' : 'The recipe box'}</h2>
			<p>
				{data.recipes.length
					? `${data.recipes.length} saved recipe${data.recipes.length === 1 ? '' : 's'}`
					: 'Your family recipes will appear here.'}
			</p>
		</div>
		<label class="search">
			<span aria-hidden="true">⌕</span>
			<input bind:value={query} type="search" placeholder="Search recipes" aria-label="Search recipes" />
		</label>
	</div>

	{#if data.recipes.length === 0}
		<div class="card empty-state">
			<h2>The recipe box is empty</h2>
			<p>
				Upload a photo of a recipe card, clipping, or PDF. It will wait in the activity queue
				until the home OCR worker picks it up.
			</p>
			<a class="btn" href="/upload">Add the first recipe</a>
		</div>
	{:else if filteredRecipes.length === 0}
		<div class="card empty-state">
			<h2>No recipes match “{query}”</h2>
			<p>Try a shorter search or clear the search box.</p>
			<button class="btn secondary" type="button" onclick={() => (query = '')}>Clear search</button>
		</div>
	{:else}
		<div class="recipe-grid">
			{#each filteredRecipes as recipe (recipe.id)}
				<a class="recipe-tile card" href={`/recipes/${recipe.id}`}>
					<div class="recipe-thumb">
						<img
							src={recipe.has_original ? `/api/recipes/${recipe.id}/image` : '/sample-card.jpg'}
							alt={`${recipe.title} recipe card`}
							loading="lazy"
						/>
					</div>
					<div class="recipe-meta">
						<div class="recipe-title-row">
							<h3 class="serif">{recipe.title}</h3>
							<span class="status-pill ready">Ready</span>
						</div>
						<p class="snippet">{recipe.preview || 'No preview available.'}</p>
						<div class="recipe-foot">
							<span>{recipe.source_filename}</span>
							<span class="open">Open recipe →</span>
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
		grid-template-columns: minmax(0, 1.05fr) minmax(340px, 0.95fr);
		gap: 64px;
		align-items: center;
		padding: 34px 0 68px;
	}

	h1 {
		font-family: 'Iowan Old Style', 'Palatino Linotype', Palatino, Georgia, serif;
		font-size: clamp(42px, 5.8vw, 72px);
		line-height: 0.98;
		letter-spacing: -0.035em;
		font-weight: 500;
		margin: 18px 0 22px;
		max-width: 640px;
	}

	h1 em {
		color: var(--accent);
		font-style: italic;
	}

	.lede {
		font-family: 'Iowan Old Style', 'Palatino Linotype', Palatino, Georgia, serif;
		font-size: 18px;
		line-height: 1.6;
		color: #6f6658;
		max-width: 520px;
		margin: 0 0 28px;
	}

	.hero-actions {
		display: flex;
		gap: 10px;
		flex-wrap: wrap;
	}

	.formats {
		margin-top: 14px;
		display: flex;
		flex-wrap: wrap;
		gap: 7px;
		font-size: 11px;
		color: #8c8172;
	}

	.formats span {
		padding: 4px 8px;
		border-radius: 6px;
		background: rgba(255, 255, 255, 0.5);
		border: 1px solid rgba(100, 80, 50, 0.1);
	}

	.stack {
		position: relative;
		min-height: 430px;
		display: grid;
		place-items: center;
	}

	.paper {
		position: absolute;
		width: 320px;
		border-radius: 6px;
		background: #fffdf7;
		box-shadow: 0 18px 38px rgba(68, 50, 26, 0.16);
		border: 1px solid rgba(87, 65, 31, 0.1);
	}

	.paper.back-one {
		height: 280px;
		transform: rotate(7deg) translate(65px, -8px);
		opacity: 0.86;
		background: repeating-linear-gradient(
			transparent 0 27px,
			rgba(84, 72, 54, 0.1) 27px 28px
		), #fffdf7;
	}

	.paper.back-two {
		height: 285px;
		transform: rotate(-8deg) translate(-42px, 26px);
		opacity: 0.74;
		background: repeating-linear-gradient(
			transparent 0 27px,
			rgba(84, 72, 54, 0.1) 27px 28px
		), #fffdf7;
	}

	.paper.front {
		z-index: 2;
		padding: 14px;
		transform: rotate(-2deg) translateY(4px);
	}

	.tape {
		position: absolute;
		width: 74px;
		height: 22px;
		background: rgba(229, 207, 162, 0.62);
		transform: rotate(-2deg);
		top: -9px;
		left: 50%;
		margin-left: -37px;
	}

	.paper.front img {
		width: 100%;
		height: 225px;
		object-fit: cover;
		display: block;
		border-radius: 2px;
		filter: saturate(0.86) contrast(1.03);
	}

	.paper-title {
		padding: 11px 4px 3px;
		font-family: 'Iowan Old Style', Georgia, serif;
		font-size: 20px;
		font-weight: 600;
	}

	.stack-badge {
		position: absolute;
		right: 0;
		bottom: 16px;
		z-index: 4;
		display: flex;
		align-items: center;
		gap: 11px;
		padding: 12px 14px;
		border-radius: 14px;
		background: #fffdf8;
		border: 1px solid var(--line);
		box-shadow: 0 12px 24px rgba(65, 47, 22, 0.12);
		font-size: 12px;
	}

	.stack-badge strong {
		display: block;
		font-size: 15px;
		color: #34523d;
	}

	.stack-badge span {
		display: block;
		font-size: 11px;
		color: #8a7e6e;
		margin-top: 2px;
	}

	.stack-badge .dot {
		width: 10px;
		height: 10px;
		border-radius: 50%;
		background: #68a178;
		box-shadow: 0 0 0 4px rgba(104, 161, 120, 0.14);
	}

	.section-head {
		display: flex;
		align-items: end;
		justify-content: space-between;
		gap: 24px;
		margin-bottom: 20px;
	}

	.section-head h2 {
		font-size: 31px;
		font-weight: 500;
		letter-spacing: -0.025em;
		margin: 0 0 5px;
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
		padding: 10px 12px;
		border-radius: 10px;
		border: 1px solid rgba(89, 68, 36, 0.16);
		background: rgba(255, 253, 247, 0.7);
		color: #8b8070;
		font-size: 13px;
	}

	.search input {
		border: 0;
		background: transparent;
		outline: none;
		width: 100%;
		color: var(--ink);
	}

	.recipe-grid {
		display: grid;
		grid-template-columns: repeat(3, minmax(0, 1fr));
		gap: 20px;
	}

	.recipe-tile {
		display: flex;
		flex-direction: column;
		overflow: hidden;
		text-decoration: none;
		transition:
			transform 0.16s ease,
			box-shadow 0.16s ease;
	}

	.recipe-tile:hover {
		transform: translateY(-3px);
		box-shadow: 0 16px 34px rgba(68, 50, 26, 0.12);
	}

	.recipe-thumb {
		height: 170px;
		background: #e6dccb;
		overflow: hidden;
	}

	.recipe-thumb img {
		width: 100%;
		height: 100%;
		object-fit: cover;
		display: block;
		filter: saturate(0.82) sepia(0.05);
	}

	.recipe-meta {
		padding: 16px 17px 17px;
		display: flex;
		flex-direction: column;
		gap: 10px;
		flex: 1;
	}

	.recipe-title-row {
		display: flex;
		align-items: start;
		justify-content: space-between;
		gap: 12px;
	}

	.recipe-title-row h3 {
		margin: 0;
		font-size: 20px;
		font-weight: 600;
		line-height: 1.15;
	}

	.snippet {
		margin: 0;
		color: #7c7365;
		font-size: 13px;
		line-height: 1.5;
		flex: 1;
		display: -webkit-box;
		-webkit-line-clamp: 3;
		line-clamp: 3;
		-webkit-box-orient: vertical;
		overflow: hidden;
	}

	.recipe-foot {
		display: flex;
		justify-content: space-between;
		gap: 10px;
		padding-top: 11px;
		border-top: 1px solid rgba(88, 66, 34, 0.1);
		color: #9a8e7c;
		font-size: 11px;
	}

	.recipe-foot span:first-child {
		overflow: hidden;
		text-overflow: ellipsis;
		white-space: nowrap;
	}

	.recipe-foot .open {
		color: #996144;
		font-weight: 650;
		white-space: nowrap;
	}

	@media (max-width: 950px) {
		.hero {
			grid-template-columns: 1fr;
			gap: 26px;
			padding-top: 18px;
		}

		.stack {
			min-height: 360px;
		}

		.recipe-grid {
			grid-template-columns: 1fr;
		}

		.section-head {
			align-items: start;
			flex-direction: column;
		}

		.search {
			width: 100%;
		}
	}

	@media (max-width: 520px) {
		h1 {
			font-size: 40px;
		}

		.stack {
			transform: scale(0.88);
			margin: -26px 0;
		}

		.stack-badge {
			right: -8px;
		}
	}
</style>
