<script lang="ts">
	import Chart from 'chart.js/auto';
	import { theme, cssVar } from '$lib/stores/theme';
	import type { ChartConfiguration } from 'chart.js';
	let { config, label }: { config: ChartConfiguration; label: string } = $props();
	let canvas = $state<HTMLCanvasElement>();
	$effect(() => {
		$theme;
		if (!canvas) return;
		const text = cssVar('--text-secondary') || cssVar('--text-muted');
		const options = config.options ?? {};
		const scales =
			config.type === 'radar'
				? options.scales
				: Object.fromEntries(
						['x', 'y'].map((key) => {
							const axis = options.scales?.[key];
							return [
								key,
								{
									...axis,
									grid: { color: cssVar('--border') },
									ticks: { ...axis?.ticks, color: text },
									title: { ...(axis && 'title' in axis ? axis.title : {}), color: text },
								},
							];
						}),
					);
		const chart = new Chart(canvas, {
			...config,
			options: {
				responsive: true,
				maintainAspectRatio: false,
				animation: false,
				color: text,
				...options,
				scales,
			},
		});
		return () => chart.destroy();
	});
</script>

<div class="plot"><canvas aria-label={label} bind:this={canvas}></canvas></div>

<style>
	.plot {
		height: 300px;
		min-width: 0;
		position: relative;
	}
</style>
