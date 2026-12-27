<script lang="ts">
	import {
		changedStatements,
		research,
		format,
		type Company,
		type Evidence,
		type Observation,
	} from '$lib/research';
	import Metrics from './Metrics.svelte';
	let { companies }: { companies: Company[] } = $props();
	let main = $derived(companies[0]);
	let endpoint = $derived('/' + encodeURIComponent(main.id) + '/snapshots');
	let timeline = $derived(research<Observation[]>(endpoint));
	let historical = $state<Company | null>(null);
	let busy = $state(false);
	let error = $state(false);
	let doc = $derived(historical ?? main);
	let report = $derived(doc.health!);
	let changes = $derived(historical ? changedStatements(historical, main) : null);
	let sameModel = $derived(report.version === main.health?.version && report.model === main.health?.model);

	let level = $state('All');
	let available = $derived(report.checks.filter((c) => c.available).length);
	let signals = $derived(report.signals.filter((s) => level === 'All' || s.severity === level));
	const date = (v: string) => new Date(v).toLocaleString('sv-SE', { timeZone: 'Europe/Stockholm' });
	const fmt = (n: number | null | undefined, u: string) =>
		format(n ?? null, u === '%' ? '%' : u === '×' ? 'x' : 'money', u);
	async function view(id: number) {
		error = false;
		busy = true;
		level = 'All';
		try {
			historical = !id || id === main.observation ? null : await research<Company>(endpoint + '/' + id);
		} catch {
			error = true;
		} finally {
			busy = false;
		}
	}
</script>

{#snippet evidence(rows: Evidence[])}
	<div class="numbers">
		{#each rows as row}
			<div>
				<small>{row.label}</small>
				<b>
					{#if row.previous != null}<span>{fmt(row.previous, row.unit)} → </span>{/if}{fmt(
						row.value,
						row.unit,
					)}
				</b>
			</div>
		{/each}
	</div>
{/snippet}

{#if companies.length > 1}
	<section>
		<h3>Health comparison</h3>
		<div class="compare">
			{#each companies as c}
				<div>
					<small>{c.venue === 'XSAT' ? c.name : c.symbol} · FY {c.health?.year ?? '—'}</small>
					<b>{c.health?.score ?? '—'} / 100</b>
					<small>{c.health?.model} · {c.health?.coverage}% coverage</small>
					<small>{c.health?.signals.filter((s) => s.severity !== 'Positive').length} warnings</small>
				</div>
			{/each}
		</div>
		<p>Current observations. Compare companies using the same model and similar coverage.</p>
	</section>
{/if}

<details class="archive">
	<summary>
		Saved observations {#if main.observedAt}
			· {date(main.observedAt)} Stockholm{/if}
	</summary>
	<p>
		Each entry preserves the data and score as observed. The first capture may include years of backfilled
		figures. Publication dates can differ.
	</p>
	{#await timeline}<p>Loading saved observations…</p>
	{:then list}
		<div class="history">
			{#each list as obs}
				<button disabled={busy} class:selected={obs.id === doc.observation} onclick={() => view(obs.id)}>
					<b>{date(obs.observed_at)}</b>
					<span>FY {obs.year ?? '—'} · {obs.currency} · v{obs.model_version}</span>
					<span>{obs.score ?? '—'}/100 · {obs.coverage}% coverage · {obs.signals} signals</span>
				</button>
			{:else}<p>No saved observations.</p>{/each}
		</div>
	{:catch}<p>Observation history is temporarily unavailable.</p>{/await}
	{#if error}<p role="alert">Couldn’t load that observation. Please retry.</p>{/if}
</details>
{#if historical}
	<div class="notice">
		Viewing the saved analysis from {date(doc.observedAt!)}. The header and other tabs still show the latest
		data. <button onclick={() => view(main.observation ?? 0)}>Return to latest</button>
	</div>
	<section>
		<h3>Saved vs latest</h3>
		{#if !sameModel}
			<p>
				Model changed from {report.model} v{report.version} to {main.health?.model} v{main.health?.version}. A
				score difference may come from the rules alone.
			</p>
		{:else if main.health?.score != null && report.score != null}
			<p>
				Health score {report.score} → {main.health.score} · Coverage {report.coverage}% → {main.health
					.coverage}%
			</p>
		{/if}
		{#if changes === null}
			<p>Source or currency differs. Statement comparison is unavailable.</p>
		{:else if changes.length}
			<p>
				Changed values for the same reporting period. Provider corrections or currency conversion can also
				cause differences. Check the original filings.
			</p>
			{#each changes as change}
				<div class="rule">
					<span>{change.period} · {change.label}</span><b>
						{change.before.toLocaleString('en-GB', { maximumSignificantDigits: 12 })} → {change.after.toLocaleString(
							'en-GB',
							{ maximumSignificantDigits: 12 },
						)}
						{change.unit === 'money' || change.unit === 'price'
							? doc.currency
							: change.unit === 'count'
								? ''
								: change.unit}
					</b>
				</div>
			{/each}
		{:else}<p>No changes found among overlapping statement figures.</p>{/if}
	</section>
	<details>
		<summary>Inspect saved KPIs</summary>{#key doc.observation}<Metrics companies={[doc]} />{/key}
	</details>
{/if}
<div class="block">
	<section class="scorecard">
		<div class="scoretop">
			<div class="ring" style:--score={(report.score ?? 0) * 3.6 + 'deg'}>
				<div><strong>{report.score ?? '—'}</strong><small>of 100</small></div>
			</div>
			<div>
				<h3>Financial health</h3>
				<p>{report.model} · Model {report.version}</p>
				<span>{report.coverage}% of weighted inputs available</span>
			</div>
		</div>
		{#if report.score == null}<p class="notice">
				Overall score withheld below 60% coverage. Available factors are shown below.
			</p>{/if}
		{#each report.groups as group}
			<details>
				<summary>
					<span class="factor">
						<span>{group.name}</span><span class="track">
							<span style:width={(group.score ?? 0) + '%'}></span>
						</span><b>{group.score ?? '—'}</b>
					</span>
				</summary>
				<p>{group.used}% of {group.weight}% weight used. Input values for 0 → 100 points are shown below.</p>
				{#each group.factors as f}
					<div class="rule">
						<span>
							{f.label} <b>{fmt(f.value, f.unit)}</b><small>
								{fmt(f.low, f.unit)} → {fmt(f.high, f.unit)}
							</small>
						</span><b>{f.points ?? '—'} pts</b>
					</div>
				{/each}
			</details>
		{/each}
		<details>
			<summary>How the score works</summary>
			{#if report.model.includes('statements only')}<p>
					Spotlight provides fewer financial fields. This assessment excludes valuation and cash-flow factors
					and uses the reported statement measures below. Compare within this model only.
				</p>{/if}
			<p>
				Each group divides its weight equally between factors. Scores vary linearly between the two
				thresholds, capped at 0 and 100. Lower debt and lower valuation multiples score higher. Missing inputs
				receive no weight. The total divides the weighted sum by the available weight.
			</p>
			<p>
				Annual figures use FY {report.year ?? '—'}. Current returns and positive valuation multiples use
				snapshot data. Valuation divides each multiple by its sector median across at least five listings.
			</p>
			{#each ['price_earnings_ttm', 'price_book_fq'] as k}
				{@const med = doc.benchmarks?.[k]}
				{#if med}<p>
						{k === 'price_book_fq' ? 'P/B' : 'P/E'} · {fmt(doc.current[k], '×')} vs {fmt(med.value, '×')} median
						({med.n} listings)
					</p>{/if}
			{/each}
			<p>
				Thresholds are research assumptions. Scores describe the measured inputs and do not predict returns.
				Banks and financial firms use equity and return measures in place of industrial cash flow rules.
			</p>
		</details>
	</section>
	<section>
		<div class="heading">
			<h3>Signals</h3>
			<select aria-label="Filter signals" bind:value={level}>
				{#each ['All', 'High', 'Watch', 'Positive'] as label}<option value={label}>
						{label} ({label === 'All'
							? report.signals.length
							: report.signals.filter((s) => s.severity === label).length})
					</option>{/each}
			</select>
		</div>
		<p>
			{available} of {report.checks.length} checks evaluated. Expand a signal for the figures and possible explanations.
		</p>
		{#each signals as signal, i (signal.title)}
			<details open={i === 0}>
				<summary>
					<span
						class="badge"
						class:high={signal.severity === 'High'}
						class:positive={signal.severity === 'Positive'}
					>
						{signal.severity}
					</span>{signal.title}
				</summary>
				<p>
					{#if signal.period === 'FY ' + report.year && signal.evidence.some((e) => e.previous != null)}
						FY {report.prior} → FY {report.year}
					{:else}{signal.period}{/if}
				</p>
				{@render evidence(signal.evidence)}
				<p>{signal.reason}</p>
			</details>
		{:else}<p>No matching signals among the checks with enough data.</p>{/each}
		<details>
			<summary>Check coverage</summary>
			{#each report.checks as check}
				<div class="rule">
					<span>{check.title}</span><small>
						{!check.available
							? 'Missing inputs'
							: report.signals.some((s) => s.title === check.title)
								? 'Triggered'
								: 'Clear'}
					</small>
				</div>
			{/each}
		</details>
	</section>
</div>
<section>
	<h3>What changed</h3>
	<p>
		Annual comparisons use {report.prior ? 'FY ' + report.prior + ' → ' : ''}FY {report.year ??
			'unavailable'}. Quarterly figures compare the same quarter a year earlier. Possible drivers should be
		verified against company reports.
	</p>
	{#each report.findings as f}
		<div class="finding">
			<h4>{f.title}</h4>
			{@render evidence(f.evidence)}
			<p>{f.reason}</p>
		</div>
	{:else}<p>Insufficient financial data to explain changes.</p>{/each}
</section>
{#if doc.priorInputs}<p>
		Prior FY {doc.priorInputs.year} also uses observation #{doc.priorInputs.id} for {doc.priorInputs.fields.join(
			', ',
		)}.
	</p>{/if}
<p>
	<a href={doc.source} target="_blank" rel="noreferrer">Source figures ↗</a>
	{#if doc.fiscalEnd}
		· Fiscal year end {doc.fiscalEnd}{/if}
	{#if doc.quarterEnd}
		· Latest quarter {doc.quarterEnd}{/if}
	{#if doc.earningsDate}
		· Provider earnings date {doc.earningsDate}{/if}
</p>

<style>
	.block {
		display: grid;
		grid-template-columns: minmax(0, 0.95fr) minmax(0, 1.15fr);
		gap: 16px;
		align-items: start;
	}
	section {
		min-width: 0;
		background: var(--bg-surface);
		border: 1px solid var(--border);
		border-radius: 14px;
		padding: 20px;
		margin-bottom: 16px;
	}
	h3 {
		font: 700 17px var(--font-heading);
	}
	h4 {
		font-weight: 600;
		font-size: 14px;
	}
	p,
	small,
	.scoretop span,
	.history span {
		color: var(--text-muted);
		font-size: 12px;
	}
	p {
		margin: 8px 0;
		line-height: 1.55;
	}
	small {
		display: block;
	}
	b {
		font: 600 12px var(--font-mono);
	}
	.scoretop,
	.heading,
	.rule,
	.history button {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 12px;
	}
	.scoretop {
		justify-content: start;
		padding-bottom: 18px;
	}
	.ring,
	.ring div {
		display: grid;
		place-items: center;
		border-radius: 50%;
		align-content: center;
	}
	.ring {
		background: conic-gradient(var(--accent) var(--score), var(--bg-hover) 0deg);
		width: 94px;
		height: 94px;
		flex-shrink: 0;
	}
	.ring div {
		width: 82px;
		height: 82px;
		background: var(--bg-surface);
	}
	strong {
		font: 700 24px var(--font-mono);
	}
	summary {
		cursor: pointer;
		list-style-position: inside;
		font-weight: 600;
		padding: 12px 0;
	}
	summary::marker {
		color: var(--text-muted);
		font-size: 10px;
	}
	details,
	.finding {
		border-top: 1px solid var(--border);
	}
	.archive {
		border: 0;
		margin-bottom: 8px;
		color: var(--text-muted);
	}
	.factor {
		display: inline-grid;
		width: calc(100% - 23px);
		grid-template-columns: 1.8fr 1fr 44px;
		gap: 8px;
		align-items: center;
		vertical-align: middle;
	}
	.factor b {
		text-align: right;
	}
	.track {
		height: 6px;
		border-radius: 4px;
		background: var(--bg-hover);
	}
	.track span {
		background: var(--accent);
		border-radius: 4px;
		height: 100%;
		display: block;
	}
	.badge {
		font: 600 11px var(--font-mono);
		padding: 3px 6px;
		border-radius: 5px;
		color: var(--gold);
		background: var(--bg-hover);
		margin-right: 7px;
	}
	.high {
		color: var(--negative);
		background: var(--negative-bg);
	}
	.positive {
		color: var(--positive);
		background: var(--positive-bg);
	}
	.finding {
		padding-top: 14px;
		margin-top: 12px;
	}
	.numbers,
	.compare {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(190px, 100%), 1fr));
		gap: 10px;
		padding: 12px;
		background: var(--bg);
		border-radius: 9px;
		margin: 6px 0;
	}
	.numbers b span {
		color: var(--text-muted);
	}
	.rule {
		flex-wrap: wrap;
		padding: 7px 0;
		font-size: 12px;
	}
	.rule small,
	.rule b {
		flex-shrink: 0;
	}
	.history {
		max-height: 210px;
		overflow: auto;
	}
	.history button {
		flex-wrap: wrap;
		width: 100%;
		padding: 10px;
		color: var(--text);
		text-align: left;
	}
	.history button:hover,
	.history .selected {
		background: var(--accent-dim);
	}
	.notice {
		padding: 12px;
		background: var(--accent-dim);
		margin-bottom: 14px;
		color: var(--text);
	}
	.notice button {
		color: var(--accent);
		font-weight: bold;
	}
	@media (max-width: 1100px) {
		.block {
			grid-template-columns: 1fr;
			gap: 0;
		}
	}
	@media (max-width: 600px) {
		section {
			padding: 12px;
		}
		.factor {
			grid-template-columns: 1.6fr 0.6fr 36px;
			font-size: 12px;
		}
		.ring {
			width: 78px;
			height: 78px;
		}
		.ring div {
			width: 68px;
			height: 68px;
		}
		.numbers {
			grid-template-columns: 1fr;
		}
	}
</style>
