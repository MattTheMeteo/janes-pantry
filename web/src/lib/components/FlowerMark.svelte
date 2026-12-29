<script lang="ts">
	let { size = 34 }: { size?: number } = $props();
</script>

<svg width={size} height={size} viewBox="0 0 48 48" fill="none" aria-hidden="true">
	<g transform="translate(24 24)">
		<path d="M0-3C-8-8-8-19 0-22C8-19 8-8 0-3Z" fill="#8f65c0" transform="rotate(0)" />
		<path d="M0-3C-8-8-8-19 0-22C8-19 8-8 0-3Z" fill="#a77bd3" transform="rotate(72) scale(0.94)" />
		<path
			d="M0-3C-8-8-8-19 0-22C8-19 8-8 0-3Z"
			fill="#7d52ae"
			transform="rotate(144) scale(0.98)"
		/>
		<path
			d="M0-3C-8-8-8-19 0-22C8-19 8-8 0-3Z"
			fill="#9a70cb"
			transform="rotate(216) scale(0.92)"
		/>
		<path d="M0-3C-8-8-8-19 0-22C8-19 8-8 0-3Z" fill="#8459b5" transform="rotate(288)" />
		<circle r="5.2" fill="#d3aa5c" />
		<circle r="2.1" cx="-1" cy="-1" fill="#f5dea7" />
		<path
			d="M0 2V6M2 0H6M-2 0H-6"
			stroke="#d3aa5c"
			stroke-width="1.2"
			stroke-linecap="round"
			opacity="0.55"
		/>
	</g>
</svg>
