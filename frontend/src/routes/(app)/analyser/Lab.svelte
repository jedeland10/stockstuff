<script lang="ts">
	import { format, research, type Company } from '$lib/research';
	import { defaultPeers, type PeerSet, type ValuationData } from '$lib/valuation';
	import Competitors from './Competitors.svelte';
	import Valuation from './Valuation.svelte';
	import FairValue from './FairValue.svelte';
	import CashFlow from './CashFlow.svelte';
	let {
		company,
		companies,
		tab,
		changeTab,
	}: { company: Company; companies: Company[]; tab: string; changeTab: (label: string) => void } = $props();
	let tries = $state(0);
	let scope = $state('auto');
	let excluded = $state<string[]>([]);
	let query = $state('');
	// A user may look up a comparable before completing an unsaved calculation.
	let openedModel = $state(false);
	$effect(() => {
		if (tab === 'Fair Value') openedModel = true;
	});
	function matches(name: string, symbol: string) {
		return (name + ' ' + symbol).toLocaleLowerCase('sv').includes(query.trim().toLocaleLowerCase('sv'));
	}
	let url = $derived('/' + encodeURIComponent(company.id));
	let peers = $derived.by(() => {
		tries;
		return research<PeerSet>(url + '/peers');
	});
	let valuation = $derived.by(() => {
		tries;
		return research<ValuationData>(url + '/valuation');
	});
</script>

<div class="lab">
	{#if tab === 'Cash Flow'}
		{#if companies.length}<CashFlow {companies} {changeTab} />{:else}<p>
				Cash flow needs a financial statement for this listing.
			</p>{/if}
	{/if}
	{#if tab !== 'Cash Flow' || openedModel}
		<div hidden={tab === 'Cash Flow'}>
			{#await peers}
				<p role="status">Matching companies from the latest financial archive…</p>
			{:then set}
				{@const candidates =
					scope === 'auto'
						? defaultPeers(set.peers)
						: scope === 'sector'
							? set.peers.filter((p) => p.sector === company.sector)
							: set.peers.filter((p) => p.direct)}
				{@const group = candidates.filter((p) => !excluded.includes(p.id))}
				<div class="top">
					<div>
						<h3>
							{tab === 'Competitors'
								? 'Peer analysis'
								: tab === 'Valuation'
									? 'Relative valuation'
									: 'Fair value models'}
						</h3>
						<p>
							{group.length} peers · {(scope === 'industry' ||
							(scope === 'auto' && candidates.length && candidates.every((p) => p.direct))
								? company.industry
								: company.sector) ?? 'No matching classification'}
						</p>
					</div>
					<select aria-label="Peer group" bind:value={scope}>
						<option value="auto">Closest peers</option><option value="industry">Same industry</option><option
							value="sector"
						>
							Whole sector
						</option>
					</select>
				</div>
				<details>
					<summary>
						Review peers and selection rules{group.length < candidates.length
							? ' · ' + (candidates.length - group.length) + ' excluded'
							: ''}
					</summary>
					<p>
						We select up to 20 companies from the same industry. If fewer than three match, we add sector
						peers. Within each group we prioritise the same business model, then similar market values in the
						same currency. We group common class suffixes by company name and exclude the selected issuer.
						Check the names before relying on a comparison.
					</p>
					<p>
						Values use the most recent saved observation within 30 days. Medians and percentile ranks require
						three other companies with usable figures. Multiples exclude non-positive inputs.
					</p>
					{#if candidates.length}
						<div class="top">
							<input aria-label="Filter peer list" placeholder="Find a peer…" bind:value={query} />
							<button
								class="link"
								onclick={() => {
									excluded = [];
									query = '';
								}}
							>
								Restore all peers
							</button>
						</div>
						<p>Uncheck a company to exclude it from the three tabs for this listing.</p>
						<div class="choices">
							{#each candidates.filter((p) => matches(p.name, p.symbol)) as p (p.id)}
								<label>
									<input
										type="checkbox"
										checked={!excluded.includes(p.id)}
										onchange={(e) =>
											(excluded = e.currentTarget.checked
												? excluded.filter((id) => id !== p.id)
												: [...excluded, p.id])}
									/>
									<span>
										{p.name}<small>{p.industry ?? p.sector} · {format(p.cap, 'money', p.currency)}</small>
									</span>
								</label>
							{:else}<p>No matching peers.</p>{/each}
						</div>
					{:else}<p>
							Try a broader peer group. A new database needs a market-wide financial refresh before other
							listings appear.
						</p>{/if}
				</details>
				{#if tab === 'Competitors'}<Competitors {set} peers={group} />{/if}
				{#if tab !== 'Competitors' || openedModel}
					<div hidden={tab === 'Competitors'}>
						{#await valuation}<p role="status">Checking historical closes and fiscal-year ratios…</p>
						{:then history}
							{@const quote = company.current.close == null ? history.quote : null}
							{@const comparison = quote
								? { ...set, target: { ...set.target, current: quote.current, asOf: quote.asOf } }
								: set}
							{#if history.stale}<p class="warning">
									Some live feeds are unavailable. Using the last saved history.
								</p>{/if}
							{#if quote}
								<p class="warning">
									Stock Analysis supplied a reference close of {format(
										quote.price,
										'price',
										company.currency,
									)} on {quote.asOf}
									and the associated multiples. The listing may trade infrequently. Check the date before using
									the price.
								</p>
							{/if}
							{#if tab === 'Valuation'}<Valuation set={comparison} peers={group} {history} {company} />{/if}
							{#if openedModel}
								<div hidden={tab !== 'Fair Value'}>
									<FairValue {company} set={comparison} peers={group} {history} {changeTab} />
								</div>
							{/if}
							<p>
								Historical inputs {history.observed ? '· collected ' + history.observed.slice(0, 10) : ''}
								{#each history.sources as src}<a href={src.url} target="_blank" rel="noreferrer">
										{src.name === 'close' ? 'Yahoo Finance prices' : 'Stock Analysis ' + src.name} ↗
									</a>{/each}
							</p>
							{#if history.warnings.length}<p class="warning">
									{history.warnings.join(' · ')}. Some measures may be missing.
								</p>{/if}
						{:catch}<p>
								Historical inputs unavailable. <button class="link" onclick={() => tries++}>Retry</button>
							</p>{/await}
					</div>
				{/if}
			{:catch}<p>
					Couldn’t load the comparison set. <button class="link" onclick={() => tries++}>Retry</button>
				</p>{/await}
		</div>
	{/if}
</div>

<style>
	.choices {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(100%, 290px), 1fr));
		gap: 10px;
		overflow: auto;
		max-height: 250px;
		padding: 8px 0;
	}
	.choices label {
		display: flex;
		align-items: flex-start;
		gap: 8px;
		font-size: 13px;
		overflow-wrap: anywhere;
		cursor: pointer;
	}
	.choices input {
		accent-color: var(--accent);
		margin-top: 3px;
		flex-shrink: 0;
	}
	.choices small {
		margin-top: 4px;
	}
	.lab :global(section) {
		background: var(--bg-surface);
		border: 1px solid var(--border);
		border-radius: 14px;
		padding: 18px;
		margin: 16px 0;
		min-width: 0;
	}
	.lab :global(h3) {
		font: 700 18px var(--font-heading);
	}
	.lab :global(h4) {
		font: 700 14px var(--font-heading);
	}
	.lab :global(p) {
		color: var(--text-muted);
		line-height: 1.6;
		margin: 8px 0;
		font-size: 12px;
	}
	.lab :global(small) {
		display: block;
		font: 11px var(--font-mono);
		color: var(--text-muted);
	}
	.lab :global(.top) {
		display: flex;
		align-items: center;
		justify-content: space-between;
		gap: 12px;
		flex-wrap: wrap;
	}
	.lab :global(.tiles) {
		display: grid;
		grid-template-columns: repeat(auto-fit, minmax(min(150px, 100%), 1fr));
		gap: 10px;
		margin: 14px 0;
	}
	.lab :global(.tile) {
		background: var(--bg-elevated);
		padding: 14px;
		border: 1px solid var(--border);
		border-radius: 10px;
		overflow-wrap: anywhere;
	}
	.lab :global(.tile strong) {
		font: 600 19px var(--font-mono);
		display: block;
		margin: 6px 0;
		color: var(--text);
	}
	.lab :global(.accent) {
		color: var(--accent);
	}
	.lab :global(summary) {
		cursor: pointer;
		color: var(--accent);
		padding: 6px 0;
	}
	.lab :global(.scroll) {
		max-height: 490px;
		overflow: auto;
		border: 1px solid var(--border);
		border-radius: 10px;
		margin: 12px 0;
	}
	.lab :global(table) {
		width: 100%;
		border-spacing: 0;
		border-collapse: separate;
		white-space: nowrap;
		font: 12px var(--font-mono);
		text-align: right;
	}
	.lab :global(th),
	.lab :global(td) {
		padding: 11px 12px;
		border-bottom: 1px solid var(--border);
		background: var(--bg-surface);
	}
	.lab :global(th) {
		background: var(--bg-elevated);
		position: sticky;
		top: 0;
		color: var(--text-muted);
		z-index: 2;
	}
	.lab :global(tr > :first-child) {
		position: sticky;
		left: 0;
		z-index: 1;
		text-align: left;
		max-width: 205px;
		text-overflow: ellipsis;
		overflow: hidden;
	}
	.lab :global(tr > th:first-child) {
		z-index: 3;
	}
	.lab :global(tr.selected td) {
		background: var(--bg-hover);
		color: var(--accent);
	}
	.lab :global(.pair) {
		display: grid;
		grid-template-columns: repeat(2, minmax(0, 1fr));
		gap: 14px;
	}
	.lab :global(.pill) {
		border-radius: 6px;
		background: var(--bg-hover);
		padding: 7px 12px;
		color: var(--text);
	}
	.lab :global(.pill.active) {
		background: var(--accent-dim);
		color: var(--accent);
	}
	.lab :global(select) {
		max-width: 100%;
	}
	@media (max-width: 1150px) {
		.lab :global(.pair) {
			display: block;
		}
	}
	@media (max-width: 600px) {
		.lab :global(section) {
			padding: 11px;
		}
		.lab :global(.tiles) {
			grid-template-columns: 1fr 1fr;
		}
		.lab :global(.tile) {
			padding: 10px;
		}
		.lab :global(.tile strong) {
			font-size: 15px;
		}
		.lab :global(tr > :first-child) {
			max-width: 124px;
		}
		.lab :global(td),
		.lab :global(th) {
			padding: 10px 8px;
		}
	}
</style>
