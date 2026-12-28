<script lang="ts">
	import { format, type Company } from '$lib/research';
	import {
		percentile,
		valid,
		positive,
		premium,
		multiples,
		multipleKeys,
		unit,
		multipleStats,
		valuationContext,
		historyWindow,
		type Multiple,
		type PeerSet,
		type Peer,
		type ValuationData,
	} from '$lib/valuation';
	import Plot from './Plot.svelte';
	let {
		company,
		history,
		set,
		peers,
	}: { company: Company; history: ValuationData; set: PeerSet; peers: Peer[] } = $props();
	let years = $state(10);
	let key = $state<Multiple>('pe');
	let rows = $derived(historyWindow(history.rows, years));
	let stats = $derived(multipleKeys.map((k) => ({ key: k, ...multipleStats(k, rows, set, peers) })));
	let active = $derived(stats.find((s) => s.key === key)!);
	let context = $derived(valuationContext(key, set.target, peers));
	let dates = $derived(
		Array.from({ length: years }, (_, i) => (+(history.rows[0]?.year ?? 0) - years + i + 1).toString()),
	);
	let series = $derived(dates.map((y) => rows.find((r) => r.year === y)));
	let values = $derived(series.map((v) => v?.[key] ?? null));
	let common = $derived(rows.filter((r) => positive(r.price) && positive(r.epsdil)));
	let start = $derived(common.at(-1));
	let end = $derived(common[0]);
	let capital = $state('marketcap');
	let vals = $derived(series.map((r) => (capital === 'marketcap' ? r?.marketcap : r?.sharesDiluted) ?? null));
	const pct = (v: number | null) => (v == null ? '—' : (v > 0 ? '+' : '') + format(v, '%'));
	const gap = (v: number | null, metric: Multiple) =>
		metric === 'dividendyield' && valid(v) ? (v > 0 ? '+' : '') + format(v, 'price') + ' pp' : pct(v);
	const money = (v: number | undefined) => format(v ?? null, 'money', company.currency);
	const fx = (v: number | null | undefined) => format(v ?? null, 'price', company.currency);
</script>

<div class="top">
	<div>
		{#each [5, 10, 20] as n}<button class="pill" class:active={years === n} onclick={() => (years = n)}>
				{n} years
			</button>{/each}
	</div>
	<select aria-label="Valuation metric" bind:value={key}>
		{#each multipleKeys as k}<option value={k}>{multiples[k]}</option>{/each}
	</select>
</div>
<div class="tiles">
	<div class="tile">
		<small>Latest {multiples[key]}</small><strong>{format(active.current, unit(key))}</strong>{set.target
			.asOf ?? 'Date unavailable'}
	</div>
	<div class="tile">
		<small>Historical median</small><strong>{format(active.historical, unit(key))}</strong>{active.n} fiscal observations
	</div>
	<div class="tile">
		<small>vs history</small><strong>{gap(active.historicalGap, key)}</strong>{active.rank == null
			? 'Insufficient sample'
			: 'Percentile ' + active.rank.toFixed(0)}
	</div>
	<div class="tile">
		<small>vs peers</small><strong>{gap(active.peerGap, key)}</strong>{active.count} usable peers
	</div>
</div>
{#if active.current != null}
	<div class="context">
		<h4>What could explain the {multiples[key]}?</h4>
		{#if context.current != null && context.median != null && context.multipleMedian != null}
			<p>
				{context.label} was <strong>{format(context.current, '%')}</strong> in FY {context.year}, compared
				with a median of <strong>{format(context.median, '%')}</strong> for the {context.count} peers reporting
				both measures. Their median {multiples[key]} was {format(context.multipleMedian, unit(key))}
				against {format(active.current, unit(key))} for {company.name}.
			</p>
		{/if}
		<p>{context.hint}</p>
	</div>
{/if}
<section>
	<h3>{multiples[key]} · historical range</h3>
	{#if active.historical != null}
		<Plot
			label="Historical multiple and interquartile range"
			config={{
				type: 'line',
				data: {
					labels: dates,
					datasets: [
						{ label: multiples[key], data: values, borderColor: '#00bcdc', borderWidth: 2 },
						{
							label: '25th percentile',
							data: dates.map(() => percentile(values, 0.25)),
							borderColor: '#8498ae66',
							pointRadius: 0,
							borderWidth: 1,
						},
						{
							label: '75th percentile',
							data: dates.map(() => percentile(values, 0.75)),
							borderColor: '#8498ae66',
							pointRadius: 0,
							fill: '-1',
							backgroundColor: '#8498ae25',
							borderWidth: 1,
						},
						{
							label: 'Median',
							data: dates.map(() => active.historical),
							borderColor: '#eaa134',
							borderDash: [5, 5],
							pointRadius: 0,
							borderWidth: 2,
						},
						{
							label: 'Current',
							data: dates.map(() => active.current),
							borderColor: '#18b284',
							pointRadius: 0,
							borderDash: [3, 3],
							borderWidth: 1,
						},
					],
				},
				options: {
					scales: { y: { title: { display: true, text: unit(key) === '%' ? 'Yield (%)' : 'Multiple (×)' } } },
				},
			}}
		/>
		<p>
			Shading shows the middle half of observed values. Percentiles here describe the share of past values
			below today’s figure, with half weight for ties. A higher yield and a higher price multiple have
			different interpretations.
		</p>
	{:else}<p>
			At least three positive multiple observations or three reported yields are needed for a historical band.
			Try another metric or time window.
		</p>{/if}
</section>
<section>
	<h3>Premiums and discounts</h3>
	<div class="scroll">
		<table>
			<thead>
				<tr>
					<th>Measure</th><th>Current</th><th>5Y median</th><th>10Y median</th><th>vs {years}Y</th><th>
						Peer median
					</th><th>vs peers</th><th>Peer count</th>
				</tr>
			</thead>
			<tbody>
				{#each stats as s}
					<tr class:selected={s.key === key}>
						<td><button onclick={() => (key = s.key)}>{multiples[s.key]}</button></td><td>
							{format(s.current, unit(s.key))}
						</td>
						{#each [5, 10] as n}
							{@const sample = historyWindow(history.rows, n)
								.map((r) => r[s.key])
								.filter(valid)}
							<td>
								{sample.length >= 3 ? format(percentile(sample), unit(s.key)) : '—'}
								<small>{sample.length} obs.</small>
							</td>
						{/each}
						<td>{gap(s.historicalGap, s.key)}</td><td>{format(s.industry, unit(s.key))}</td><td>
							{gap(s.peerGap, s.key)}
						</td><td>{s.count}</td>
					</tr>
				{/each}
			</tbody>
		</table>
	</div>
	<p>
		Multiple differences use current ÷ median − 1. Yield differences use percentage points (pp). Fiscal
		windows end at the last available year. Provider definitions and reporting dates may differ from the live
		snapshot.
	</p>
</section>
{#if history.rows.length}
	<section>
		<h3>Price and earnings</h3>
		{#if start && end && common.length > 1}
			{@const priceChange = premium(end.price, start.price)}
			{@const epsChange = premium(end.epsdil, start.epsdil)}
			{@const change = premium(end.price! / end.epsdil!, start.price! / start.epsdil!)}
			<div class="tiles">
				<div class="tile"><small>Price change</small><strong>{pct(priceChange)}</strong></div>
				<div class="tile"><small>Diluted EPS change</small><strong>{pct(epsChange)}</strong></div>
				<div class="tile"><small>Implied P/E change</small><strong>{pct(change)}</strong></div>
			</div>
			<p>
				FY {start.year} → FY {end.year} · Multiplying the EPS growth factor by the P/E change factor gives the price
				growth factor. This decomposition uses matched prices and positive EPS throughout the endpoints. It excludes
				dividends.
			</p>
			<Plot
				label="Share price and earnings indexed to 100"
				config={{
					type: 'line',
					data: {
						labels: dates,
						datasets: [
							{
								label: 'Price',
								borderColor: '#00bcdc',
								data: series.map((r) =>
									r?.price && +r.year >= +start!.year ? (100 * r.price) / start!.price! : null,
								),
							},
							{
								label: 'EPS',
								borderColor: '#eaa134',
								data: series.map((r) =>
									valid(r?.epsdil) && +r!.year >= +start!.year ? (100 * r!.epsdil) / start!.epsdil! : null,
								),
							},
						],
					},
					options: { scales: { y: { title: { display: true, text: 'Index · ' + start.year + ' = 100' } } } },
				}}
			/>
		{:else}<p>
				Two years of matched market closes and positive EPS are required to decompose price movements.
			</p>{/if}
	</section>
	<section>
		<div class="top">
			<h3>Company size</h3>
			<select aria-label="Size metric" bind:value={capital}>
				<option value="marketcap">Market value</option><option value="sharesDiluted">
					Diluted share count
				</option>
			</select>
		</div>

		{#if vals.some(valid)}<Plot
				label="Market capitalisation or diluted shares"
				config={{
					type: 'bar',
					data: {
						labels: dates,
						datasets: [
							{
								label:
									capital === 'marketcap'
										? 'Market value · ' + company.currency
										: 'Weighted average diluted shares',
								data: vals,
								backgroundColor: '#00bcdc99',
							},
						],
					},
					options: { scales: { y: { beginAtZero: true } } },
				}}
			/>
		{:else}<p>Historical data for this measure is unavailable.</p>{/if}
	</section>
	<section>
		<h3>Fiscal-year inputs</h3>
		<div class="scroll">
			<table>
				<thead>
					<tr>
						<th>Period</th><th>Close</th><th>EPS</th><th>Market value</th><th>
							Diluted shares
						</th>{#each multipleKeys as k}<th>{multiples[k]}</th>{/each}
					</tr>
				</thead>
				<tbody>
					{#each rows as row}<tr>
							<td>{row.period ?? row.year}{row.inferredMonth ? ' *' : ''}</td><td>
								{fx(row.price ?? row.providerClose)}{row.providerClose ? ' ‡' : ''}
							</td><td>
								{fx(row.epsdil)}
							</td><td>{money(row.marketcap)}{row.estimatedCap ? ' †' : ''}</td><td>
								{format(row.sharesDiluted ?? null, 'count')}
							</td>
							{#each multipleKeys as k}<td>
									{format(row[k] ?? null, unit(k))}{k === 'pe' && row.derivedPE ? ' †' : ''}
								</td>{/each}
						</tr>{/each}
				</tbody>
			</table>
		</div>
		<p>
			* Fiscal month inferred from the latest year end. † P/E calculated from monthly close and diluted EPS,
			or market value estimated using weighted diluted shares. Other multiples are provider figures. Unmarked
			closes are split-adjusted monthly prices, excluding dividend adjustments.
			{#if rows.some((r) => r.providerClose)}‡ Stock Analysis closes can include distribution adjustments.
				These figures are excluded from the price and earnings calculation.{/if} Backfilled statements may reflect
			later revisions.
		</p>
	</section>
{/if}

<style>
	.context {
		border-left: 3px solid var(--accent);
		padding: 3px 14px;
		margin: 18px 0;
	}
	.context strong {
		color: var(--text);
	}
</style>
