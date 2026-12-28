<script lang="ts">
	import { format } from '$lib/research';
	import {
		labels,
		annualLabels,
		annualComparison,
		unit,
		measure,
		position,
		percentile,
		lowerBetter,
		valid,
		type PeerSet,
		type Peer,
	} from '$lib/valuation';
	import Plot from './Plot.svelte';
	let { set, peers }: { set: PeerSet; peers: Peer[] } = $props();
	let target = $derived(set.target);
	let years = $derived(Object.keys(target.annual).sort().reverse());
	let year = $state('');
	let selectedYear = $derived(year || years[0] || '');
	let order = $state('margin');
	let pair = $state('growth');
	let trend = $state('margin');
	let focus = $state('');
	let other = $derived(peers.find((p) => p.id === focus) ?? peers[0]);
	let all = $derived([target, ...peers]);
	let keys = $derived(Object.keys(labels).filter((k) => all.some((p) => value(p, k) != null)));
	function value(p: Peer, k: string) {
		return measure(p, k, selectedYear);
	}
	let ranks = $derived.by(() => {
		const samples: Record<string, number[]> = {};
		for (const k of keys) samples[k] = peers.map((p) => value(p, k)).filter(valid);
		return samples;
	});
	function rank(p: Peer, k: string) {
		return position(value(p, k), ranks[k] ?? [], lowerBetter(k));
	}
	let stats = $derived(
		keys.map((k) => ({
			key: k,
			rank: rank(target, k),
			median: ranks[k].length >= 3 ? percentile(ranks[k]) : null,
		})),
	);
	let ordered = $derived(stats.filter((s) => valid(s.rank)).sort((a, b) => b.rank! - a.rank!));
	let ranking = $derived(
		all
			.filter((p) => value(p, order) != null)
			.sort((a, b) => (value(a, order)! - value(b, order)!) * (lowerBetter(order) ? 1 : -1)),
	);
	let axes = $derived(
		[...new Set(['growth', 'margin', 'cash', 'roic', 'debt', 'equity', 'pe', 'pb', ...keys])]
			.filter((k) => k !== 'dividendyield' && rank(target, k) != null && other && rank(other, k) != null)
			.slice(0, 8),
	);
	let xy = $derived(pair === 'growth' ? ['growth', 'pe'] : ['debt', 'margin']);
	let points = $derived(all.filter((p) => xy.every((k) => value(p, k) != null)));
	let dates = $derived(
		years.length
			? Array.from({ length: Math.min(10, +years[0] - Number(years.at(-1)) + 1) }, (_, i) =>
					String(+years[0] - i),
				).reverse()
			: [],
	);
	let trends = $derived(dates.map((y) => annualComparison(target, peers, trend, y)));
	let ranked = $state(false);
	let measurements = $derived(trends.filter((s) => s.rank != null));
	const name = (p: Peer) => (p.venue === 'XSAT' ? p.name : p.symbol);
	const colour = (p: Peer) => (p.id === target.id ? '#00badb' : p.id === other?.id ? '#e6a233' : '#8997a8');
	function tone(n: number | null) {
		return n == null
			? 'transparent'
			: 'color-mix(in srgb,var(' +
					(n >= 50 ? '--positive' : '--negative') +
					') ' +
					(Math.abs(n - 50) * 0.5 + 3) +
					'%,var(--bg-surface))';
	}
</script>

{#if !peers.length}<p>
		No comparable companies in this group. Restore excluded companies or try a broader sector.
	</p>{:else}
	<div class="top">
		<label>
			Fiscal year <select aria-label="Peer fiscal year" bind:value={year}>
				<option value="">{years[0] ?? 'Unavailable'} · latest</option>{#each years.slice(1) as y}<option>
						{y}
					</option>{/each}
			</select>
		</label>
		<label>
			Highlight <select aria-label="Highlight peer" bind:value={focus}>
				<option value="">Closest · {peers[0].name}</option>{#each peers as p}<option value={p.id}>
						{p.name}
					</option>{/each}
			</select>
		</label>
	</div>
	<p>
		Annual ratios share a fiscal year. Trading multiples and yield use each listing’s latest snapshot. Higher
		percentile means a higher value except for debt and price multiples, where lower values rank higher.
	</p>
	{#if ordered.length >= 2}
		<div class="tiles">
			{#each [ordered[0], ordered[ordered.length - 1]] as s, i}
				<div class="tile">
					<small>{i ? 'Lowest relative rank' : 'Highest relative rank'}</small><strong>
						{labels[s.key]} · {format(value(target, s.key), unit(s.key))}
					</strong>
					<span>
						Percentile {s.rank?.toFixed(0)} · median {format(s.median, unit(s.key))} · {ranks[s.key].length} peers
					</span>
				</div>
			{/each}
		</div>
	{/if}
	<div class="pair">
		<section>
			<h4>Relative profile</h4>
			{#if axes.length >= 3}
				<Plot
					label="Percentile comparison"
					config={{
						type: 'radar',
						data: {
							labels: axes.map((k) => labels[k]),
							datasets: [target, other].map((p) => ({
								label: name(p),
								data: axes.map((k) => rank(p, k)!),
								borderColor: colour(p),
								backgroundColor: colour(p) + '28',
								pointRadius: 3,
								borderWidth: 2,
							})),
						},
						options: {
							scales: {
								r: {
									min: 0,
									max: 100,
									grid: { color: '#8293aa55' },
									angleLines: { color: '#8293aa55' },
									ticks: { display: false },
									pointLabels: { color: '#8997a8', font: { size: 10 } },
								},
							},
						},
					}}
				/>
			{:else}<p>Three shared, ranked measures are needed for a radar chart.</p>{/if}
		</section>
		<section>
			<div class="top">
				<h4>Peer distribution</h4>
				<select aria-label="Scatter axes" bind:value={pair}>
					<option value="growth">Growth vs P/E</option><option value="debt">Debt vs margin</option>
				</select>
			</div>
			{#if points.length >= 2}
				<Plot
					label="Peer scatter plot"
					config={{
						type: 'scatter',
						data: {
							datasets: points.map((p) => ({
								label: name(p),
								data: [{ x: value(p, xy[0])!, y: value(p, xy[1])! }],
								pointRadius: p === target || p === other ? 7 : 4,
								backgroundColor: colour(p),
							})),
						},
						options: {
							plugins: { legend: { display: false } },
							scales: {
								x: { title: { display: true, text: labels[xy[0]] + ' (%)' } },
								y: { title: { display: true, text: labels[xy[1]] + (pair === 'growth' ? ' (×)' : ' (%)') } },
							},
						},
					}}
				/>
				<p>
					{points.length} listings with both values · Cyan {name(target)} · Gold {name(other)}. Hover for
					names.
				</p>
			{:else}<p>Insufficient paired observations for these axes.</p>{/if}
		</section>
	</div>
	<section>
		<h3>Benchmark details</h3>
		<div class="scroll">
			<table>
				<thead>
					<tr>
						<th>Metric</th><th>{name(target)}</th><th>{name(other)}</th><th>Peer median</th><th>
							Percentile
						</th><th>Sample</th>
					</tr>
				</thead>
				<tbody>
					{#each stats as s}
						<tr>
							<td>{labels[s.key]}</td><td>{format(value(target, s.key), unit(s.key))}</td><td>
								{format(value(other, s.key), unit(s.key))}
							</td><td>{format(s.median, unit(s.key))}</td><td style:background={tone(s.rank)}>
								{s.rank?.toFixed(0) ?? '—'}
							</td><td>{ranks[s.key].length}</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
	</section>
	<section>
		<div class="top">
			<h3>Competitive history</h3>
			<select aria-label="Trend metric" bind:value={trend}>
				{#each Object.entries(annualLabels) as [k, l]}<option value={k}>{l}</option>{/each}
			</select>
		</div>
		<div class="switch">
			<button class="pill" class:active={!ranked} aria-pressed={!ranked} onclick={() => (ranked = false)}>
				Reported ratios
			</button>
			<button class="pill" class:active={ranked} aria-pressed={ranked} onclick={() => (ranked = true)}>
				Percentile history
			</button>
		</div>
		{#if ranked}
			{#if measurements.length >= 2}
				{@const first = measurements[0]}
				{@const last = measurements[measurements.length - 1]}
				<p>
					{name(target)} moved from percentile {first.rank?.toFixed(0)} in FY {first.year} ({first.count} peers)
					to {last.rank?.toFixed(0)} in FY {last.year} ({last.count} peers).
				</p>
				<Plot
					label="Historical peer percentiles"
					config={{
						type: 'line',
						data: {
							labels: dates,
							datasets: [
								{
									label: name(target),
									data: trends.map((s) => s.rank),
									borderColor: colour(target),
									borderWidth: 2,
								},
								{
									label: 'Median rank',
									data: dates.map(() => 50),
									borderColor: '#8997a8',
									borderDash: [5, 5],
									pointRadius: 0,
								},
							],
						},
						options: { scales: { y: { min: 0, max: 100, title: { display: true, text: 'Percentile' } } } },
					}}
				/>
			{:else}<p>
					Two fiscal years with at least three matching peers per year are needed for a percentile trend.
				</p>{/if}
		{:else if trends.some((t) => t.current != null || t.median != null)}
			<Plot
				label="Historical comparison"
				config={{
					type: 'line',
					data: {
						labels: dates,
						datasets: [
							...[target, other].map((p) => ({
								label: name(p),
								data: dates.map((y) => measure(p, trend, y)),
								borderColor: colour(p),
								borderWidth: 2,
							})),
							{
								label: 'Peer median',
								data: trends.map((t) => t.median),
								borderColor: '#8997a8',
								borderDash: [5, 5],
							},
						],
					},
					options: {
						scales: { y: { title: { display: true, text: unit(trend) === '%' ? 'Percent' : 'Multiple' } } },
					},
				}}
			/>
		{:else}<p>No comparable figures for this metric.</p>{/if}
		<details>
			<summary>Annual observations</summary>
			<div class="scroll">
				<table>
					<thead>
						<tr>
							<th>Fiscal year</th><th>{name(target)}</th><th>{name(other)}</th><th>Peer median</th><th>
								Percentile
							</th><th>Sample</th>
						</tr>
					</thead>
					<tbody>
						{#each [...trends].reverse() as t}
							<tr>
								<td>{t.year}</td><td>{format(t.current, unit(trend))}</td><td>
									{format(measure(other, trend, t.year), unit(trend))}
								</td><td>{format(t.median, unit(trend))}</td><td style:background={tone(t.rank)}>
									{t.rank?.toFixed(0) ?? '—'}
								</td><td>{t.count}</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		</details>
		<p>
			The same peer group is used throughout. Gaps indicate missing data. Historical results reflect today’s
			surviving listings.
		</p>
	</section>
	<section>
		<div class="top">
			<h3>Ranking & heatmap</h3>
			<select aria-label="Ranking metric" bind:value={order}>
				{#each keys as k}<option value={k}>{labels[k]}</option>{/each}
			</select>
		</div>
		<p>
			Ordered by {labels[order]} · {lowerBetter(order) ? 'lowest' : 'highest'} first. Green indicates higher relative
			rank. Select a company to open its analysis.
		</p>
		<div class="scroll">
			<table>
				<thead>
					<tr>
						<th>Company</th><th>Rank</th><th>Market value</th>{#each keys as k}<th>
								<button onclick={() => (order = k)}>{labels[k]}</button>
							</th>{/each}<th>Observed</th>
					</tr>
				</thead>
				<tbody>
					{#each [...ranking, ...all.filter((p) => value(p, order) == null)] as p, i}
						<tr class:selected={p.id === target.id}>
							<td><a href={'/analyser?id=' + encodeURIComponent(p.id)} title={p.name}>{p.name}</a></td><td>
								{i < ranking.length ? ranking.findIndex((r) => value(r, order) === value(p, order)) + 1 : '—'}
							</td><td>{format(p.cap, 'money', p.currency)}</td>
							{#each keys as k}<td style:background={tone(rank(p, k))}>
									{format(value(p, k), unit(k))}
								</td>{/each}<td>{p.observed ?? p.asOf ?? '—'}</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
	</section>
{/if}

<style>
	.switch {
		margin: 12px 0;
		display: flex;
		flex-wrap: wrap;
		gap: 4px;
	}
	label {
		font-size: 12px;
		color: var(--text-muted);
	}
	select {
		margin-left: 5px;
	}
	label:last-child {
		max-width: min(100%, 390px);
	}
</style>
