<script lang="ts">
	import { format, type Company } from '$lib/research';
	import {
		defaults,
		normalizedCash,
		inputs,
		dcf,
		impliedGrowth,
		dividendValue,
		graham,
		valid,
		positive,
		cagr,
		premium,
		percentile,
		measure,
		historyWindow,
		multipleStats,
		multiples,
		type Assumptions,
		type Multiple,
		type PeerSet,
		type Peer,
		type ValuationData,
	} from '$lib/valuation';
	let {
		company,
		history,
		set,
		peers,
		changeTab,
	}: {
		company: Company;
		history: ValuationData;
		set: PeerSet;
		peers: Peer[];
		changeTab: (label: string) => void;
	} = $props();
	let initial = $derived(inputs(company, history));
	let cases = $state(structuredClone(defaults));
	let scenario = $state('Base');
	let a = $derived(cases[scenario]);
	let manual = $state<number | undefined>();
	let typedPrice = $state<number | undefined>();
	let dividend = $state<number | undefined>();
	let dividendGrowth = $state(2);
	let multiple = $state<Multiple>('pe');
	let years = $state(5);
	let price = $derived(typedPrice ?? initial.price);
	let operatingMode = $state(false);
	let sales = $state<number | undefined>();
	let revenue = $derived(sales ?? initial.salesPerShare);
	function startingCash(c: Assumptions) {
		return operatingMode ? normalizedCash(revenue, c) : (manual ?? initial.fcf);
	}
	let base = $derived(startingCash(a));
	let dps = $derived(dividend ?? initial.dps);
	let result = $derived(dcf(base, a));
	let reverse = $derived(impliedGrowth(price, base, a));
	let bookValue = $derived(graham(initial.eps, initial.book));
	let ddm = $derived(dividendValue(dps, a.discount, dividendGrowth));
	let stats = $derived(multipleStats(multiple, historyWindow(history.rows, years), set, peers));
	let driver = $derived(multiple === 'pe' ? initial.eps : multiple === 'pb' ? initial.book : base);
	let relative = $derived(positive(driver) && positive(stats.industry) ? stats.industry * driver : null);
	let historical = $derived(
		positive(driver) && positive(stats.historical) ? stats.historical * driver : null,
	);
	let methods = $derived([
		{
			name: 'Discounted cash flow',
			value: result?.value,
			desc: 'Per-share cash flow · ' + a.years + ' years',
		},
		{
			name: 'Peer ' + multiples[multiple],
			value: relative,
			desc: format(stats.industry, 'x') + ' median · ' + stats.count + ' peers',
		},
		{
			name: 'Historical ' + multiples[multiple],
			value: historical,
			desc: format(stats.historical, 'x') + ' median · ' + stats.n + ' observations',
		},
		{ name: 'Dividend discount', value: ddm, desc: 'Constant growth · ' + format(dividendGrowth, '%') },
		{ name: 'Graham number', value: bookValue, desc: 'Positive EPS and book value required' },
	]);
	const money = (v: number | null | undefined) => format(v ?? null, 'price', company.currency);
	const pct = (v: number | null | undefined) => format(v ?? null, '%');
	const ranges: { key: keyof Assumptions; label: string; min: number; max: number; step: number }[] = [
		{ key: 'growth', label: 'Annual FCF growth', min: -30, max: 40, step: 0.5 },
		{ key: 'discount', label: 'Cost of equity', min: 2, max: 25, step: 0.25 },
		{ key: 'terminal', label: 'Terminal growth', min: -3, max: 6, step: 0.25 },
		{ key: 'years', label: 'Forecast years', min: 1, max: 20, step: 1 },
		{ key: 'margin', label: 'Margin of safety', min: 0, max: 60, step: 1 },
	];
	const operations: typeof ranges = [
		{ key: 'operating', label: 'Operating margin', min: 1, max: 70, step: 0.5 },
		{ key: 'conversion', label: 'Operating profit converted to FCF', min: 5, max: 120, step: 1 },
	];
	const offsets = [-2, -1, 0, 1, 2];
	let latest = $derived(history.rows[0]);
	let prior = $derived(history.rows.find((r) => +r.year === +latest?.year - 3));
	let historicalGrowth = $derived(cagr(latest?.fcfps, prior?.fcfps, 3));
	let cashYears = $derived(historyWindow(history.rows, 5).filter((r) => valid(r.fcf) || valid(r.fcfps)));
	let peerGrowth = $derived(peers.map((p) => measure(p, 'growth', latest?.year)).filter(valid));
	let storageKey = $derived('stocklens:scenarios:v1:' + company.id + ':' + company.currency);
	type Saved = {
		operatingMode: boolean;
		sales: number | null;
		name: string;
		date: string;
		scenario: string;
		cases: Record<string, Assumptions>;
		base: number | null;
		price: number | null;
		dps: number | null;
		dividendGrowth: number;
		multiple: Multiple;
		years: number;
		value: number | null;
	};
	let saved = $state<Saved[]>([]);
	let title = $state('');
	let notice = $state('');
	$effect(() => {
		try {
			const items = JSON.parse(localStorage.getItem(storageKey) ?? '[]');
			saved = Array.isArray(items) ? items : [];
		} catch {
			notice = 'Browser storage is unavailable.';
		}
	});
	function persist(items: Saved[]) {
		try {
			localStorage.setItem(storageKey, JSON.stringify(items));
			saved = items;
			notice = 'Saved locally in this browser.';
		} catch {
			notice = 'Could not save. Check browser storage.';
		}
	}
	function save() {
		const item: Saved = {
			operatingMode,
			sales: revenue,
			name: title.trim() || scenario + ' case',
			date: new Date().toISOString(),
			scenario,
			cases: $state.snapshot(cases),
			base,
			price,
			dps,
			dividendGrowth,
			multiple,
			years,
			value: result?.value ?? null,
		};
		persist([item, ...saved]);
		title = '';
	}
	function load(item: Saved) {
		operatingMode = item.operatingMode ?? false;
		sales = item.sales ?? undefined;
		cases = $state.snapshot(item.cases);
		scenario = item.scenario;
		manual = item.base ?? undefined;
		typedPrice = item.price ?? undefined;
		dividend = item.dps ?? undefined;
		dividendGrowth = item.dividendGrowth;
		multiple = item.multiple;
		years = item.years;
		notice = 'Saved DCF assumptions loaded. Peer and historical multiples use the current data.';
	}
	function reset() {
		operatingMode = false;
		sales = undefined;
		cases = structuredClone(defaults);
		scenario = 'Base';
		manual = typedPrice = dividend = undefined;
		dividendGrowth = 2;
		multiple = 'pe';
		years = 5;
		notice = '';
	}
</script>

<section class="reported">
	<div class="top">
		<h4>Reported free cash flow</h4>
		<button class="link" onclick={() => changeTab('Cash Flow')}>Full cash flow history →</button>
	</div>
	{#if valid(history.ttm.fcf) || valid(history.ttm.fcfps)}
		<p>
			12 months {history.ttm.end ? 'to ' + history.ttm.end : '(trailing)'} ·
			<strong>{format(history.ttm.fcf ?? null, 'money', company.currency)}</strong>
			total · <strong>{money(history.ttm.fcfps)}</strong> per share
		</p>
	{:else}<p>
			Trailing cash flow is unavailable from the valuation feed. See Cash Flow for earlier reports and
			available quarterly totals.
		</p>{/if}
	{#if cashYears.length}
		<details>
			<summary>Recent fiscal years</summary>
			<div class="scroll">
				<table>
					<thead><tr><th>Fiscal year</th><th>Total free cash flow</th><th>Per share</th></tr></thead>
					<tbody>
						{#each cashYears as r}
							<tr>
								<td>{r.year}</td><td>{format(r.fcf ?? null, 'money', company.currency)}</td><td>
									{money(r.fcfps)}
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		</details>
	{/if}
</section>
{#if ['Bank', 'Financial', 'Property'].some((name) => company.health?.model.startsWith(name))}<p
		class="warning"
	>
		Debt and reinvestment have different roles in this industry. Reported free cash flow may be a poor proxy
		for shareholder cash flow. Review the sector and dividend assumptions.
	</p>{/if}
<section>
	<div class="top">
		<h3>Discounted cash flow</h3>
		<button class="link" onclick={reset}>Reset inputs</button>
	</div>
	<p>
		Illustrative scenarios in {company.currency ?? 'listing currency'} per share. Reported free cash flow is a proxy
		for equity cash flow. Adjust for net borrowing, one-off investment and dilution before relying on the output.
	</p>
	<div class="pair">
		<div>
			<label class="mode">
				<input type="checkbox" bind:checked={operatingMode} /> Estimate FCF from operating margin
			</label>
			<div class="inputs">
				{#if operatingMode}
					<label>
						Sales / share<input
							aria-label="Sales per share"
							type="number"
							step="any"
							placeholder={positive(initial.salesPerShare)
								? String(+initial.salesPerShare.toFixed(5))
								: 'Enter value'}
							bind:value={sales}
						/>
					</label>
				{:else}
					<label>
						Starting FCF / share<input
							aria-label="Starting FCF per share"
							type="number"
							step="any"
							placeholder={valid(initial.fcf) ? String(+initial.fcf.toFixed(5)) : 'Enter value'}
							bind:value={manual}
						/>
					</label>{/if}
				<label>
					Reference price<input
						aria-label="Reference price"
						type="number"
						min="0"
						step="any"
						placeholder={positive(initial.price) ? String(initial.price) : 'Enter price'}
						bind:value={typedPrice}
					/>
				</label>
			</div>
			<p>
				{operatingMode
					? 'Sales per share × operating margin × assumed FCF conversion'
					: manual == null
						? initial.cashSource
						: 'Manual cash flow estimate'} · {money(base)}. {typedPrice == null
					? initial.priceDate
						? 'Price on ' + initial.priceDate
						: 'Reference price'
					: 'Manual price'} · {money(price)}.
			</p>
			<div>
				{#each Object.keys(defaults) as s}<button
						class="pill"
						class:active={s === scenario}
						aria-pressed={s === scenario}
						onclick={() => (scenario = s)}
					>
						{s}
					</button>{/each}
			</div>
			{#if operatingMode}<p>
					{sales == null ? initial.salesSource : 'Manual sales per share'} · {money(revenue)}. The margin and
					conversion assumptions vary by scenario and stay constant through the forecast. Conversion reflects
					taxes, reinvestment and financing.
				</p>{/if}
			{#each operatingMode ? [...operations, ...ranges] : ranges as r}
				<label class="slider">
					<span>{r.label}<b>{a[r.key]}{r.key === 'years' ? '' : '%'}</b></span>
					<input
						aria-label={r.label}
						type="range"
						min={r.min}
						max={r.max}
						step={r.step}
						value={a[r.key]}
						oninput={(e) => (cases[scenario][r.key] = +e.currentTarget.value)}
					/>
				</label>
			{/each}
		</div>
		<div>
			<div class="tiles">
				<div class="tile">
					<small>{scenario} DCF / share</small><strong>{money(result?.value)}</strong>vs price {pct(
						premium(result?.value, price),
					)}
				</div>
				<div class="tile">
					<small>After safety margin</small><strong>{money(result?.entry)}</strong>{a.margin}% below estimate
				</div>
			</div>
			{#if !positive(base)}<p class="warning">
					DCF requires a positive starting cash flow. Enter a defensible normalised estimate to model a
					turnaround.
				</p>
			{:else if a.terminal >= a.discount}<p class="warning">
					Terminal growth must be below the cost of equity.
				</p>
			{:else if result}
				<p>
					{money(result.explicit)} from forecast cash flows and {money(result.terminalPV)} from terminal value.
					The terminal component represents {pct((100 * result.terminalPV) / result.value)} of the estimate.
				</p>
			{/if}
			<h4>Reverse DCF</h4>
			<div class="implied">{pct(reverse)}</div>
			{#if reverse != null}
				<p>
					Annual growth in cash flow per share implied by {money(price)} over {a.years} years, with a {pct(
						a.discount,
					)} discount rate and {pct(a.terminal)} terminal growth. Changing forecast growth alone does not affect
					this result.
				</p>
			{:else}<p>
					Requires a positive price, valid cash flows and a growth solution between −95% and 200%.
				</p>{/if}
			<p>
				Three-year FCF/share CAGR · {pct(historicalGrowth)}<br />FY {latest?.year ?? '—'} median peer sales growth
				· {pct(peerGrowth.length >= 3 ? percentile(peerGrowth) : null)}. Sales growth only provides context
				and differs from per-share cash generation.
			</p>
		</div>
	</div>
	<div class="scroll">
		<table>
			<thead>
				<tr>
					<th>Scenario</th><th>FCF / share</th>{#if operatingMode}<th>Operating margin</th><th>
							Conversion
						</th>{/if}<th>Growth</th><th>Discount</th><th>Terminal</th><th>Years</th><th>DCF / share</th><th>
						vs price
					</th><th>After margin</th>
				</tr>
			</thead>
			<tbody>
				{#each Object.entries(cases) as [s, c]}
					{@const value = dcf(startingCash(c), c)}
					<tr class:selected={s === scenario}>
						<td><button onclick={() => (scenario = s)}>{s}</button></td><td>
							{money(startingCash(c))}
						</td>{#if operatingMode}<td>{pct(c.operating)}</td><td>{pct(c.conversion)}</td>{/if}<td>
							{pct(c.growth)}
						</td><td>{pct(c.discount)}</td><td>{pct(c.terminal)}</td><td>{c.years}</td><td>
							{money(value?.value)}
						</td><td>{pct(premium(value?.value, price))}</td><td>{money(value?.entry)}</td>
					</tr>
				{/each}
			</tbody>
		</table>
	</div>
	{#if result}
		<details>
			<summary>Forecast and calculation</summary>
			<p>
				Grow starting FCF per share at the forecast rate for each year and discount each flow at the cost of
				equity. Terminal value equals the final flow × (1 + terminal growth) ÷ (cost of equity − terminal
				growth), discounted back to today. No additional debt deduction is made. The safety margin only
				affects the discounted entry figure.
			</p>
			<div class="scroll">
				<table>
					<thead><tr><th>Year</th><th>Cash flow / share</th><th>Present value</th></tr></thead>
					<tbody>
						{#each result.flows as f}<tr>
								<td>{f.year}</td><td>{money(f.cash)}</td><td>{money(f.pv)}</td>
							</tr>{/each}
					</tbody>
				</table>
			</div>
		</details>
	{/if}
</section>
<section>
	<h3>DCF sensitivity</h3>
	<p>
		Forecast growth across columns and cost of equity down rows. Select a value to apply its assumptions.
		Shading compares estimated value to the reference price.
	</p>
	<div class="scroll">
		<table>
			<thead>
				<tr>
					<th>Rate ↓ / growth →</th>{#each offsets as x}<th>{pct(a.growth + x * 2)}</th>{/each}
				</tr>
			</thead>
			<tbody>
				{#each offsets as y}<tr>
						<td>{pct(a.discount + y)}</td>
						{#each offsets as x}
							{@const g = a.growth + x * 2}
							{@const r = a.discount + y}
							{@const value = dcf(base, { ...a, growth: g, discount: r })?.value}
							{@const gap = premium(value, price)}
							<td
								class:center={x === 0 && y === 0}
								style:background={gap == null
									? ''
									: 'color-mix(in srgb,var(' +
										(gap > 0 ? '--positive' : '--negative') +
										') ' +
										Math.min(38, Math.abs(gap)) +
										'%, var(--bg-surface))'}
							>
								<button
									aria-label={'Growth ' + g + '%, discount ' + r + '%'}
									disabled={!value || g < -30 || g > 40 || r < 2 || r > 25}
									onclick={() => {
										cases[scenario].growth = g;
										cases[scenario].discount = r;
									}}
								>
									{money(value)}
								</button>
							</td>{/each}
					</tr>{/each}
			</tbody>
		</table>
	</div>
</section>
<section>
	<div class="top">
		<h3>Valuation methods</h3>
		<div>
			<select aria-label="Reference multiple" bind:value={multiple}>
				<option value="pe">P/E</option><option value="pb">P/B</option><option value="pfcf">P/FCF</option>
			</select>
			<select aria-label="Valuation lookback" bind:value={years}>
				{#each [5, 10, 20] as n}<option value={n}>{n} years</option>{/each}
			</select>
		</div>
	</div>
	<p>
		Peer and historic estimates multiply the median positive multiple by {money(driver)} per share. Three observations
		are required. The Graham reference is √(22.5 × EPS × book value per share), using EPS of {money(
			initial.eps,
		)} and book value of {money(initial.book)}.
	</p>
	<div class="inputs">
		<label>
			Annual dividend / share<input
				aria-label="Annual dividend"
				type="number"
				step="any"
				placeholder={valid(initial.dps) ? String(+initial.dps.toFixed(5)) : 'Enter dividend'}
				bind:value={dividend}
			/>
		</label>
		<label>
			Dividend growth (%)<input
				aria-label="Dividend growth"
				type="number"
				step=".25"
				bind:value={dividendGrowth}
			/>
		</label>
	</div>
	<p>
		Dividend value = next annual dividend ÷ (cost of equity − dividend growth). Dividend growth must stay
		below {pct(a.discount)}. Use only for sustainable distributions. Current dividend input · {money(dps)}.
	</p>
	<div class="scroll">
		<table>
			<thead><tr><th>Method</th><th>Estimate</th><th>vs price</th><th>Basis</th></tr></thead>
			<tbody>
				{#each methods as method}<tr>
						<td>{method.name}</td><td>{money(method.value)}</td><td>
							{pct(premium(method.value, price))}
						</td><td>{method.desc}</td>
					</tr>{/each}
			</tbody>
		</table>
	</div>
	<p>
		Results reflect the inputs and model limitations. A missing or non-positive required input leaves the
		estimate blank. These methods share inputs and should not be treated as independent evidence of future
		returns.
	</p>
</section>
<section>
	<h3>Saved scenarios</h3>
	<p>
		Save all three cases and current per-share inputs on this device for {company.name}. Saved assumptions
		stay in this browser.
	</p>
	<div class="top">
		<input aria-label="Scenario name" maxlength="80" placeholder="Scenario name" bind:value={title} /><button
			class="pill active"
			onclick={save}
			disabled={!result}
		>
			Save scenarios
		</button>
	</div>
	<p role="status">{notice}</p>
	{#each saved as item, i}<div class="top saved">
			<span>{item.name} · {money(item.value)} <small>{item.date.slice(0, 10)} · {item.scenario}</small></span>
			<div>
				<button class="pill" onclick={() => load(item)}>Load</button>
				<button class="link" onclick={() => persist(saved.filter((_, index) => index !== i))}>Remove</button>
			</div>
		</div>{/each}
</section>

<style>
	.reported strong {
		color: var(--text);
		font: 600 15px var(--font-mono);
	}
	.mode {
		display: flex;
		align-items: center;
		gap: 7px;
		margin: 12px 0;
	}
	.mode input {
		accent-color: var(--accent);
	}
	.inputs {
		display: flex;
		flex-wrap: wrap;
		gap: 12px;
		margin: 12px 0;
	}
	.inputs label {
		flex: 1;
		min-width: 118px;
		color: var(--text-muted);
		font-size: 12px;
	}
	.inputs input {
		display: block;
		width: 100%;
		margin-top: 5px;
	}
	.slider {
		display: block;
		margin: 16px 0;
	}
	.slider span {
		display: flex;
		justify-content: space-between;
	}
	.slider input {
		width: 100%;
		margin-top: 6px;
		accent-color: var(--accent);
	}
	.slider b {
		font: 600 13px var(--font-mono);
	}
	.implied {
		font: 700 29px var(--font-mono);
		color: var(--accent);
		margin-top: 8px;
	}
	.center {
		outline: 2px solid var(--accent);
		outline-offset: -2px;
	}
	.saved {
		border-top: 1px solid var(--border);
		padding: 10px 0;
	}
</style>
