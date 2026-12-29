<script lang="ts">
	import FlowerMark from '#lib/components/FlowerMark.svelte';
	import RecipeDropzone from '#lib/components/RecipeDropzone.svelte';
	import type { PageProps } from './$types';

	let { data, form }: PageProps = $props();
</script>

<svelte:head>
	<title>Upload a recipe · Jane's Pantry</title>
</svelte:head>

<div class="upload-layout">
	<section class="upload-intro">
		<FlowerMark size={42} />
		<h1>Add a recipe<br />to the box.</h1>
		<p>
			Choose one recipe card, clipping, or PDF. It will wait in the activity queue and be read the
			next time the reader is running. Transcription is done by a locally-hosted model and not sent
			to a third-party.
		</p>
	</section>

	<section class="upload-panel">
		{#if form?.error}
			<div class="notice" role="alert">{form.error}</div>
		{/if}

		<RecipeDropzone
			variant="panel"
			action=""
			maxBytes={data.maxUploadBytes}
			showServerErrors={false}
		/>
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
		max-width: 44ch;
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
</style>
