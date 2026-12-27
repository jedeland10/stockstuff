<script lang="ts">
	import {
		annual,
		compare,
		format,
		metrics,
		profitBridge,
		years,
		type Company,
		type Metric,
	} from '$lib/research';
	let { companies }: { companies: Company[] } = $props();
	let main = $derived(companies[0]);
	let year = $state('');
	let latest = $derived(years(main)[0] || companies.flatMap(years).sort().at(-1) || '');
	let selected = $derived(year || latest);
	let group = $state('');
	let filter = $state('');
	let missing = $state(false);
	let expanded = $state(new Set<string>());
	const id = (m: Metric) => m.period + m.key;
	const groups = [...new Set(metrics.map((m) => m.group))];
	let values = $derived(companies.map((c) => ({ ...c, annual: annual(c, selected) })));
	let previous = $derived(annual(main, String(+selected - 1)));
	let rows = $derived(
		metrics
			.map((m) => ({ m, data: values.map((v) => v[m.period][m.key]) }))
			.filter(
				({ m, data }) =>
					(!group || group === m.group) &&
					(m.label + ' ' + m.key.replaceAll('_', ' ')).toLowerCase().includes(filter.trim().toLowerCase()) &&
					(missing || data.some((v) => v != null)),
			),
	);
	function explain(m: Metric, data: (number | null)[]) {
		const value = data[0];
		if (value == null) return 'No figure reported or insufficient inputs for this calculation.';
		const observations = [];
		const benchmark = m.period === 'current' ? main.benchmarks?.[m.key] : null;
		if (benchmark)
			observations.push(
				compare(
					value,
					benchmark.value,
					m.unit,
					null,
					'the ' +
						main.sector +
						' median of ' +
						format(benchmark.value, m.unit) +
						' (' +
						benchmark.n +
						' listings)',
				),
			);
		if (m.period === 'annual' && previous[m.key] != null)
			observations.push(compare(value, previous[m.key]!, m.unit, main.currency, 'FY ' + (+selected - 1)));
		for (let i = 1; i < companies.length; i++) {
			const other = companies[i];
			if (data[i] == null) continue;
			if ((m.unit === 'price' || m.unit === 'money') && (!main.currency || main.currency !== other.currency))
				continue;
			if (m.period === 'quarter' && (!main.quarterEnd || main.quarterEnd !== other.quarterEnd)) continue;
			observations.push(
				compare(value, data[i]!, m.unit, main.currency, other.venue === 'XSAT' ? other.name : other.symbol),
			);
		}
		if (m.period === 'annual' && ['net_income', 'margin'].includes(m.key)) {
			const bridge = profitBridge(values[0].annual, previous);
			if (bridge)
				observations.push(
					'At last year’s margin, the change in sales would have changed profit by ' +
						format(bridge.sales, 'money', main.currency) +
						'. The margin change on this year’s sales accounts for ' +
						format(bridge.margin, 'money', main.currency) +
						'.',
				);
		}
		if (m.key === 'net_debt' || m.key === 'leverage')
			observations.push(
				value < 0 ? 'Cash exceeds debt.' : value > 0 ? 'Debt exceeds cash.' : 'Cash and debt balance.',
			);
		if (m.key === 'conversion')
			observations.push(
				value < 100
					? 'Cash generation fell short of accounting profit.'
					: 'Free cash flow covered accounting profit.',
			);
		if (m.key === 'liquidity' || m.key === 'current_ratio')
			observations.push(
				value < 1
					? 'Current liabilities exceed current assets.'
					: 'Current assets cover current liabilities.',
			);
		if (m.key === 'net_income' && value < 0) observations.push('The company reported a loss.');
		return observations.join(' ');
	}
	function toggle(key: string) {
		const next = new Set(expanded);
		if (next.has(key)) next.delete(key);
		else next.add(key);
		expanded = next;
	}
</script>

<div class="tools">
	<input aria-label="Filter KPIs" placeholder="Find a KPI…" bind:value={filter} />
	<select aria-label="KPI category" bind:value={group}>
		<option value="">All categories</option>{#each groups as g}<option>{g}</option>{/each}
	</select>
	<select aria-label="Statement year" bind:value={year}>
		<option value="">FY {latest || 'unavailable'} · latest</option>
		{#each [...new Set(companies.flatMap(years))].sort().reverse() as y}<option value={y}>
				FY {y}
			</option>{/each}
	</select>
	<label><input type="checkbox" bind:checked={missing} /> Show missing</label>
	<button
		class="link"
		onclick={() => (expanded = expanded.size ? new Set() : new Set(rows.map((r) => id(r.m))))}
	>
		{expanded.size ? 'Collapse' : 'Explain'} all
	</button>
</div>
<p class="muted">
	{rows.length} KPIs · Select a KPI name for analysis. Annual figures use the same fiscal year across companies.
	Sector medians include Stockholm and NGM share classes where at least five values exist. Possible drivers are
	hypotheses. pp = percentage points.
</p>
{#if new Set(companies.map((c) => c.currency)).size > 1}
	<p class="warning">Currencies differ. Monetary gaps are omitted. No FX conversion is applied.</p>
{/if}
{#if new Set(companies.map((c) => c.quarterEnd)).size > 1}
	<p class="warning">Quarter ends differ. Check the dates before comparing.</p>
{/if}
<div class="gridwrap">
	<table>
		<thead>
			<tr>
				<th scope="col">Indicator</th>{#each companies as c}<th>
						{c.venue === 'XSAT' ? c.name : c.symbol}<small>{c.currency ?? '—'}</small>
					</th>{/each}
			</tr>
		</thead>
		<tbody>
			{#each rows as { m, data }, i (id(m))}
				{#if !i || rows[i - 1].m.group !== m.group}
					<tr class="category">
						<th>{m.group}</th>{#each companies as c}<td>
								{m.period === 'annual'
									? 'FY ' + (selected || '—')
									: m.period === 'quarter'
										? (c.quarterEnd ?? '—')
										: (c.asOf ?? 'Snapshot')}
							</td>{/each}
					</tr>
				{/if}
				{@const open = expanded.has(id(m))}
				<tr class:open>
					<th scope="row">
						<button aria-expanded={open} onclick={() => toggle(id(m))}>
							<span>{open ? '−' : '+'}</span>{m.label}
						</button>
					</th>
					{#each data as value}<td>{format(value, m.unit)}</td>{/each}
				</tr>
				{#if open}
					<tr>
						<td class="analysis" colspan={companies.length + 1}>
							<strong>
								{main.venue === 'XSAT' ? main.name : main.symbol} · {format(data[0], m.unit, main.currency)}
							</strong>
							{explain(m, data)}
							<p>{m.hint}</p>
						</td>
					</tr>
				{/if}
			{:else}
				<tr>
					<td colspan={companies.length + 1}>
						No matching figures. Try another category or show missing KPIs.
					</td>
				</tr>
			{/each}
		</tbody>
	</table>
</div>

<style>
	.tools {
		display: flex;
		align-items: center;
		gap: 12px;
		flex-wrap: wrap;
		margin: 20px 0 10px;
	}
	label {
		display: flex;
		align-items: center;
		gap: 6px;
		color: var(--text-muted);
	}
	.link {
		margin-left: auto;
	}
	.gridwrap {
		overflow: auto;
		margin-top: 16px;
		border: 1px solid var(--border);
		border-radius: 12px;
		max-height: 68vh;
	}
	table {
		width: 100%;
		border-spacing: 0;
		border-collapse: separate;
		text-align: right;
		font: 12px var(--font-mono);
	}
	th,
	td {
		min-width: 132px;
		padding: 12px 16px;
		border-bottom: 1px solid var(--border);
		background: var(--bg-surface);
	}
	th:first-child {
		text-align: left;
		position: sticky;
		left: 0;
		min-width: 190px;
		font: 500 13px var(--font-ui);
	}
	thead th {
		position: sticky;
		top: 0;
		z-index: 2;
		background: var(--bg-elevated);
	}
	thead th:first-child {
		z-index: 3;
	}
	small {
		display: block;
		color: var(--text-muted);
	}
	th button {
		display: flex;
		text-align: left;
		width: 100%;
		align-items: center;
		gap: 10px;
	}
	span,
	strong {
		color: var(--accent);
	}
	.category > * {
		background: var(--bg);
		color: var(--text-muted);
		font-size: 11px;
	}
	.category th:first-child {
		color: var(--accent);
		font-weight: 600;
	}
	.open > *,
	tr:hover > td,
	tr:hover > th {
		background: var(--bg-hover);
	}
	.analysis {
		text-align: left;
		line-height: 1.6;
		font-family: var(--font-ui);
		white-space: normal;
	}
	.analysis p {
		margin: 4px 0;
		color: var(--text-secondary);
		max-width: min(76ch, 72vw);
	}
	@media (max-width: 600px) {
		th,
		td {
			padding: 10px 8px;
			min-width: 106px;
		}
		th:first-child {
			min-width: 125px;
			max-width: 145px;
			font-size: 12px;
		}
		.tools {
			gap: 7px;
		}
		.tools input:first-child {
			max-width: 145px;
		}
	}
</style>
