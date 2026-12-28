<script lang="ts">
	import { page } from '$app/stores';
	import { goto } from '$app/navigation';
	import {
		annual,
		format,
		research,
		venues,
		years,
		type Listing,
		type Company,
		type Story,
	} from '$lib/research';
	import Metrics from './Metrics.svelte';
	import History from './History.svelte';
	import HealthPanel from './HealthPanel.svelte';
	import Lab from './Lab.svelte';

	const directory = research<{ listings: Listing[]; unavailable: string[] }>();
	let listings = $state<Listing[]>([]);
	let unavailable = $state<string[]>([]);
	let failed = $state(false);
	directory
		.then((d) => {
			listings = d.listings.sort((a, b) => a.name.localeCompare(b.name, 'sv'));
			unavailable = d.unavailable;
		})
		.catch(() => (failed = true));
	// A tab-only URL change must keep the selection and unsaved Fair Value cases alive.
	let selection = $derived($page.url.searchParams.getAll('id').join('|'));
	let ids = $derived([...new Set(selection ? selection.split('|') : [])].slice(0, 4));
	let primary = $derived(
		listings.find((l) => l.id === (ids[0] ?? 'OMXSTO:VOLV_B')) ?? (!ids.length ? listings[0] : undefined),
	);
	let selected = $derived(
		primary
			? [
					primary,
					...ids
						.slice(1)
						.map((id) => listings.find((l) => l.id === id))
						.filter((l): l is Listing => !!l),
				]
			: [],
	);
	let query = $state('');
	let venue = $state('');
	type Summary = {
		score: number | null;
		coverage: number;
		model: string;
		year: string | null;
		signals: string[];
		observed_at: string;
	};
	let summaries = $state<Record<string, Summary>>({});
	let signal = $state('');
	let model = $state('');
	let scoreOrder = $state('');
	let summaryError = $state(false);
	$effect(() => {
		if (!show) return;
		const ctrl = new AbortController();
		research<Record<string, Summary>>('/health', ctrl.signal)
			.then((result) => {
				if (!ctrl.signal.aborted) {
					summaries = result;
					summaryError = false;
				}
			})
			.catch(() => {
				if (!ctrl.signal.aborted) summaryError = true;
			});
		return () => ctrl.abort();
	});
	function resetSearch() {
		show = false;
		adding = false;
		query = '';
		venue = '';
		signal = '';
		model = '';
		scoreOrder = '';
	}
	function matches(l: Listing) {
		const item = summaries[l.id];
		if (model && item?.model !== model) return false;
		if (signal === 'Missing') return item?.score == null;
		return !signal || item?.signals.includes(signal);
	}
	function sortScore(a: Listing, b: Listing) {
		if (!scoreOrder) return 0;
		const first = summaries[a.id]?.score;
		const second = summaries[b.id]?.score;
		if (first == null) return second == null ? 0 : 1;
		if (second == null) return -1;
		return scoreOrder === 'asc' ? first - second : second - first;
	}
	let show = $state(false);
	let adding = $state(false);
	const tabs = ['Analysis', 'KPIs', 'Cash Flow', 'Competitors', 'Valuation', 'Fair Value', 'News', 'History'];
	const slug = (label: string) => label.toLowerCase().replaceAll(' ', '-');
	let tab = $derived(tabs.find((label) => slug(label) === $page.url.searchParams.get('tab')) ?? 'Analysis');
	function changeTab(label: string) {
		const url = new URL($page.url);
		if (label === 'Analysis') url.searchParams.delete('tab');
		else url.searchParams.set('tab', slug(label));
		goto(url, { noScroll: true, keepFocus: true, replaceState: true });
	}
	let retry = $state(0);
	let data = $state<Company[]>([]);
	let errors = $state<string[]>([]);
	let loading = $state(false);
	const normalize = (s: string) =>
		s
			.toLowerCase()
			.replace(/\.st$/, '')
			.replace(/[^a-z0-9åäö]/g, '');
	let results = $derived(
		listings
			.filter(
				(l) =>
					matches(l) &&
					(!venue || l.venue === venue) &&
					(!adding || !selected.some((c) => c.id === l.id)) &&
					(normalize(l.symbol).includes(normalize(query)) || normalize(l.name).includes(normalize(query))),
			)
			.sort(sortScore),
	);
	function navigate(newIds: string[]) {
		const params = new URLSearchParams();
		newIds.forEach((id) => params.append('id', id));
		if (tab === 'Cash Flow') params.set('tab', slug(tab));
		goto('/analyser?' + params, { noScroll: true });
		resetSearch();
	}
	function choose(l: Listing) {
		navigate(adding ? [...selected.map((c) => c.id), l.id] : [l.id]);
	}
	let input = $state<HTMLInputElement>();
	function search(compare: boolean) {
		adding = compare;
		show = true;
		input?.focus();
	}
	$effect(() => {
		retry;
		const rows = selected;
		const ctrl = new AbortController();
		data = [];
		errors = [];
		if (!rows.length) {
			loading = false;
			return;
		}
		loading = true;
		Promise.allSettled(
			rows.map((c) => research<Company>('/' + encodeURIComponent(c.id) + '/financials', ctrl.signal)),
		).then((all) => {
			if (ctrl.signal.aborted) return;
			errors = rows.filter((_, i) => all[i].status === 'rejected').map((c) => c.name);
			if (all[0].status === 'fulfilled')
				data = all.flatMap((r) => (r.status === 'fulfilled' ? [r.value] : []));
			loading = false;
		});
		return () => ctrl.abort();
	});
	let main = $derived(
		data[0] ??
			(primary && errors.length
				? ({
						...primary,
						annual: {},
						current: { market_cap_basic: primary.cap },
						quarter: {},
						quarterEnd: null,
						asOf: null,
						source: '',
					} as Company)
				: undefined),
	);
	let year = $derived(main ? years(main)[0] : null);
	let latest = $derived(year ? annual(main, year) : {});
	let last = $derived(year ? annual(main, String(+year - 1)) : {});
	let stories = $derived(
		main && tab === 'News' ? research<Story[]>('/' + encodeURIComponent(main.id) + '/news') : null,
	);
</script>

<svelte:head><title>Company analyser · StockLens</title></svelte:head>
<div class="research">
	<div class="inner">
		<header>
			<div>
				<small>SWEDEN / EQUITIES</small>
				<h1>Company analyser</h1>
			</div>
			{#if listings.length}<button class="link" onclick={() => search(false)}>
					Browse {listings.length.toLocaleString('en-GB')} listings ↗
				</button>{/if}
		</header>
		{#if failed}
			<p class="warning">
				Couldn’t load the listing directory. <button onclick={() => location.reload()}>Retry</button>
			</p>
		{:else if !listings.length}<p role="status">Loading Swedish listings…</p>
		{:else}
			{#if unavailable.length}<p class="warning">
					{unavailable.join(', ')} temporarily unavailable. Directory coverage is partial.
				</p>{/if}
			<div class="picker">
				<div class="search">
					<input
						aria-label="Company search"
						bind:this={input}
						bind:value={query}
						onfocus={() => (show = true)}
						oninput={() => (show = true)}
						onkeydown={(e) => {
							if (e.key === 'Escape') {
								resetSearch();
								input?.blur();
							}
							if (e.key === 'Enter' && results.length) {
								choose(results[0]);
								input?.blur();
							}
						}}
						placeholder={adding && show ? 'Add a company to compare…' : 'Search by company or symbol…'}
					/>
					{#if show}<button
							class="secondary"
							onclick={() => {
								resetSearch();
							}}
						>
							Cancel
						</button>
					{:else}<button
							class="primary"
							disabled={!primary || selected.length >= 4}
							onclick={() => search(true)}
						>
							+ Compare
						</button>{/if}
				</div>
				{#if show}
					<div class="options">
						<div class="row">
							<strong>{adding ? 'Compare with' : 'Select company'} · {results.length}</strong><select
								aria-label="Venue"
								bind:value={venue}
							>
								<option value="">All venues</option>{#each Object.entries(venues) as [v, label]}<option
										value={v}
									>
										{label}
									</option>{/each}
							</select>
						</div>
						{#if summaryError}<p class="warning">
								Saved scores unavailable.
							</p>{:else if Object.keys(summaries).length}
							<div class="filters">
								<select aria-label="Score model" bind:value={model}>
									<option value="">All models</option>
									{#each [...new Set(Object.values(summaries).map((r) => r.model))].sort() as name}<option>
											{name}
										</option>{/each}
								</select>
								<select aria-label="Signal type" bind:value={signal}>
									<option value="">All signals</option>
									<option value="High">High severity</option><option value="Watch">Watch</option><option
										value="Positive"
									>
										Positive
									</option><option value="Missing">No score</option>
								</select>
								<select aria-label="Score order" bind:value={scoreOrder}>
									<option value="">Name A–Z</option><option value="desc">Highest score</option><option
										value="asc"
									>
										Lowest score
									</option>
								</select>
							</div>
							<p class="muted">
								Latest saved scores · Use the same model for comparisons. Open a listing for current inputs.
							</p>
						{/if}
						<div class="list">
							{#each results as l}
								{@const summary = summaries[l.id]}
								<button onclick={() => choose(l)}>
									<span>{l.name}<small>{venues[l.venue]} · {l.symbol}</small></span>
									{#if summary}
										<span class="summary">
											{summary.score ?? '—'} / 100
											<small>{summary.model} · {summary.coverage}% coverage</small>
										</span>
									{/if}
								</button>
							{:else}<p>No listings found.</p>{/each}
						</div>
					</div>
				{/if}
			</div>
			{#if primary && ids.length > selected.length}<p class="warning">
					One or more comparison listings are unavailable.
				</p>{/if}
			{#if !primary}<p class="warning">This listing is unavailable. Search for the company by name.</p>{/if}
			{#if selected.length > 1}<div class="chips">
					{#each selected as c}
						<div>
							<button
								title="Make primary company"
								onclick={() => navigate([c.id, ...selected.filter((s) => s.id !== c.id).map((s) => s.id)])}
							>
								{c.name}
							</button>
							<button
								aria-label={'Remove ' + c.name}
								onclick={() => navigate(selected.filter((s) => s.id !== c.id).map((s) => s.id))}
							>
								×
							</button>
						</div>
					{/each}
				</div>{/if}
			{#if errors.length}<p class="warning">
					Financial data unavailable for {errors.join(', ')}.
					<button class="link" onclick={() => retry++}>Retry</button>
				</p>{/if}
			{#if loading}<p role="status">Loading financials…</p>{/if}
			{#if main}
				{#if data.some((c) => c.venue === 'LOCAL')}<p class="warning">
						Saved EUR figures from the stock follower are in use. These listings may be outdated or inactive.
					</p>{/if}
				{#if data.some((c) => c.archived)}<p class="warning">
						Showing archived data for {data
							.filter((c) => c.archived)
							.map((c) => c.name)
							.join(', ')}. Live data is unavailable.
					</p>{/if}
				{#if data.some((c) => c.archiveError)}<p class="warning">
						Could not save this observation. Financials remain available.
					</p>{/if}
				<article>
					<div class="row">
						<div>
							<small>{venues[main.venue]} · {main.symbol}</small>
							<h2>{main.name}</h2>
							<p class="muted">{[main.sector, main.industry].filter(Boolean).join(' / ')}</p>
						</div>
						<div class="quote">
							<strong>
								{format(
									main.current.close ?? main.current.market_cap_basic,
									main.current.close != null ? 'price' : 'money',
									main.currency,
								)}
							</strong>
							<p class="muted">
								{main.current.close != null ? 'Close · ' + (main.asOf ?? 'date unavailable') : 'Market value'}
							</p>
						</div>
					</div>
					{#if year}
						<div class="cards">
							{#each [['Revenue', 'total_revenue'], ['Sales growth', 'growth'], ['Net margin', 'margin'], ['Free cash flow', 'free_cash_flow'], ['Net income', 'net_income'], ['Total assets', 'total_assets'], ['Equity', 'total_equity']]
								.filter(([, k]) => latest[k] != null)
								.slice(0, 4) as [label, k]}
								<div>
									<small>{label} · FY {year}</small><strong>
										{format(latest[k], ['growth', 'margin'].includes(k) ? '%' : 'money', main.currency)}
									</strong>
								</div>
							{/each}
						</div>
						{#if tab === 'KPIs' && latest.margin != null && last.margin != null && latest.growth != null}
							{@const delta = latest.margin - last.margin}
							<p class="insight">
								In FY {year}, sales {latest.growth === 0
									? 'were flat'
									: (latest.growth > 0 ? 'rose ' : 'fell ') + format(Math.abs(latest.growth), '%')} and net margin
								{delta === 0
									? 'was unchanged'
									: (delta > 0 ? 'widened ' : 'narrowed ') +
										format(Math.abs(delta), 'price') +
										' percentage points'}.
								{#if delta !== 0 && latest.gross != null && last.gross != null}
									{#if (latest.gross - last.gross) * delta > 0}Gross margin moved in the same direction. Check
										pricing, product mix and input costs.
									{:else}Gross margin {latest.gross === last.gross ? 'held steady' : 'moved the other way'}.
										Check overhead, interest and taxes for possible explanations.{/if}
								{/if}
							</p>
						{/if}
					{/if}
				</article>
				{#if selected.length > 1}<p class="muted">
						Select a company above to make it the focus of analysis, news and history.
					</p>{/if}
				<nav>
					{#each tabs as item}<button
							aria-pressed={tab === item}
							class:active={tab === item}
							onclick={() => changeTab(item)}
						>
							{item}
						</button>{/each}
				</nav>
				{#if tab === 'Analysis'}
					{#if main.health}
						{#key main.id}<HealthPanel companies={data} />{/key}
					{:else}<p>Analysis unavailable for this listing. Try News or History.</p>{/if}
				{:else if tab === 'KPIs'}
					{#if data.length}{#key main.id}<Metrics companies={data} />{/key}{:else}<p>
							Try News or History while the financial feed is unavailable.
						</p>{/if}
				{:else if ['Cash Flow', 'Competitors', 'Valuation', 'Fair Value'].includes(tab)}
					{#key main.id}<Lab company={main} companies={data} {tab} {changeTab} />{/key}
				{:else if tab === 'History'}<History company={main} />
				{:else if stories}
					<p class="muted">
						Swedish Google News matches for {main.name}. Names may overlap with other companies.
					</p>
					{#await stories}<p>Loading news…</p>
					{:then list}
						{#each list as story}
							<a class="story" href={story.url} target="_blank" rel="noreferrer">
								<small>{story.source} · {story.date.slice(0, 10)}</small>{story.title} ↗
							</a>
						{:else}<p>No matching headlines found.</p>{/each}
					{:catch}<p class="warning">
							The news feed is unavailable. <button
								class="link"
								onclick={() => (stories = research<Story[]>('/' + encodeURIComponent(main.id) + '/news'))}
							>
								Retry
							</button>
						</p>{/await}
				{/if}
				<footer>
					Financial data · {#each data as c}<a href={c.source} target="_blank" rel="noreferrer">
							{c.symbol} / {c.venue === 'XSAT'
								? 'Spotlight'
								: c.venue === 'LOCAL'
									? 'Yahoo Finance'
									: 'TradingView'} ↗
						</a>
					{/each}
					<p>
						Data may be delayed. Coverage varies by listing and share class. A dash means unavailable. Figures
						use each listing’s currency.
					</p>
				</footer>
			{/if}
		{/if}
	</div>
</div>

<style>
	.filters {
		display: flex;
		flex-wrap: wrap;
		gap: 8px;
		margin: 12px 0;
	}
	.filters select {
		max-width: 100%;
	}
	.list small {
		display: block;
		font-size: 10px;
	}
	.summary {
		text-align: right;
		font: 600 13px var(--font-mono);
		color: var(--accent);
	}

	.research {
		height: 100%;
		overflow: auto;
		color: var(--text);
		line-height: 1.55;
	}
	.inner {
		max-width: 1220px;
		margin: auto;
		padding: 28px clamp(16px, 4vw, 60px) 80px;
	}
	header,
	.row,
	.search,
	.chips,
	nav,
	.list button {
		display: flex;
		align-items: center;
		gap: 12px;
		justify-content: space-between;
	}
	header,
	.row,
	.chips {
		flex-wrap: wrap;
	}
	h1,
	.research :global(h2) {
		font: 800 clamp(23px, 3vw, 32px) var(--font-heading);
		letter-spacing: -0.04em;
	}
	.research :global(h2) {
		font-size: 23px;
		margin: 4px 0;
	}
	small {
		font: 11px var(--font-mono);
		color: var(--text-muted);
	}
	header small,
	article .row small {
		color: var(--accent);
		letter-spacing: 1px;
	}
	.research :global(button),
	.research :global(select) {
		cursor: pointer;
	}
	.research :global(button:disabled) {
		opacity: 0.5;
		cursor: default;
	}
	.research :global(input:not([type='checkbox'])),
	.research :global(select),
	.secondary,
	.primary {
		background: var(--bg-surface);
		border: 1px solid var(--border);
		padding: 10px 12px;
		border-radius: 8px;
		color: var(--text);
	}
	.search input {
		flex: 1;
		min-width: 0;
	}
	.primary {
		font-weight: 700;
		background: var(--accent);
		color: var(--accent-on);
		border-color: transparent;
	}
	.picker,
	article {
		margin: 20px 0;
	}
	.options,
	article {
		background: var(--bg-surface);
		border: 1px solid var(--border);
		border-radius: 14px;
		padding: 20px;
	}
	.options {
		margin-top: 8px;
	}
	.list {
		max-height: 36vh;
		overflow: auto;
		margin-top: 8px;
	}
	.list button {
		width: 100%;
		padding: 10px;
		text-align: left;
		border-top: 1px solid var(--border);
	}
	.list button:hover,
	.story:hover {
		background: var(--bg-hover);
	}
	.research :global(.link),
	.research :global(a) {
		color: var(--accent);
	}
	.research :global(.muted),
	footer {
		color: var(--text-muted);
		font-size: 12px;
	}
	.research :global(.warning) {
		margin: 12px 0;
		color: var(--gold);
	}
	.chips,
	nav {
		justify-content: start;
	}
	.chips div {
		border: 1px solid var(--border);
		border-radius: 8px;
	}
	.chips div:first-child {
		color: var(--accent);
		border-color: var(--accent);
	}
	.chips button {
		padding: 6px 9px;
	}
	.quote {
		text-align: right;
	}
	.quote strong,
	.cards strong {
		display: block;
		font: 600 19px var(--font-mono);
	}
	.cards {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(145px, 1fr));
		gap: 16px;
		border-top: 1px solid var(--border);
		padding-top: 16px;
		margin-top: 18px;
	}
	.cards strong {
		font-size: 16px;
		margin-top: 6px;
	}
	.insight {
		margin-top: 18px;
		padding: 12px 16px;
		border-left: 3px solid var(--accent);
		background: var(--accent-dim);
		line-height: 1.7;
	}
	nav {
		border-bottom: 1px solid var(--border);
		margin-bottom: 16px;
	}
	nav {
		overflow-x: auto;
		flex-wrap: wrap;
		gap: 4px;
	}
	nav button {
		padding: 10px 16px;
		color: var(--text-muted);
		font-weight: 600;
		border-bottom: 2px solid transparent;
	}
	nav .active {
		color: var(--accent);
		border-color: var(--accent);
	}
	.research a.story {
		display: block;
		padding: 18px 10px;
		border-bottom: 1px solid var(--border);
		font-size: 15px;
		color: var(--text);
	}
	.story small {
		display: block;
		margin-bottom: 6px;
	}
	footer {
		margin-top: 22px;
	}
	footer a {
		margin-right: 12px;
	}
	@media (max-width: 650px) {
		nav {
			gap: 4px;
		}
		nav button {
			padding: 8px 10px;
		}
		article,
		.options {
			padding: 12px;
		}
		.cards {
			grid-template-columns: 1fr 1fr;
			gap: 14px 6px;
		}
		.cards strong {
			font-size: 13px;
		}
		.quote {
			text-align: left;
		}
		.list button {
			flex-wrap: wrap;
			gap: 4px;
		}
		.inner {
			padding: 18px 12px 90px;
		}
		.search {
			gap: 6px;
		}
	}
</style>
