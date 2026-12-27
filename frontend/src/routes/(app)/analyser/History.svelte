<script lang="ts">
	import {
		annual,
		format,
		metrics,
		milestones,
		research,
		years,
		type Profile,
		type Company,
	} from '$lib/research';
	let { company }: { company: Company } = $props();
	let events = $derived(milestones(company));
	let items = $derived(years(company));
	let choices = $derived(
		metrics.filter((m) => m.period === 'annual' && items.some((y) => annual(company, y)[m.key] != null)),
	);
	let key = $state('total_revenue');
	let metric = $derived(choices.find((m) => m.key === key) ?? choices[0]);
	let series = $derived(items.map((y) => ({ year: y, v: annual(company, y)[metric?.key] })));
	let max = $derived(Math.max(...series.map((d) => Math.abs(d.v ?? 0)), 1e-10));
	let profile = $derived(
		['LOCAL', 'XSAT'].includes(company.venue)
			? Promise.resolve<Profile>({
					facts: {},
					description: company.description ?? '',
					source: company.source,
				})
			: research<Profile>('/' + encodeURIComponent(company.id) + '/profile'),
	);
</script>

<section>
	<h2>Company background</h2>
	{#await profile}
		<p>Loading profile…</p>
	{:then bio}
		<div class="facts">
			{#each Object.entries(bio.facts) as [label, value]}<div><small>{label}</small>{value}</div>{/each}
		</div>
		{#if bio.description}
			<p>{bio.description.split(/(?<=\.)\s/)[0]}</p>
			{#each bio.description
				.split(/(?<=\.)\s/)
				.slice(1)
				.filter( (s) => /formerly|founded|incorporated|established|changed its name|merged/i.test(s) ) as event}<p>
					{event}
				</p>{/each}
		{:else}<p>Background unavailable for this listing.</p>{/if}
		<a href={bio.source} target="_blank" rel="noreferrer">Full company profile ↗</a>
	{:catch}<p>Company profile unavailable. Financial history is shown separately.</p>{/await}
</section>
{#if events.length}
	<section>
		<h2>Financial milestones</h2>
		{#each events as event}
			<p class="event"><b>FY {event.year}</b> {event.text}</p>
		{/each}
	</section>
{/if}
<section>
	<div class="head">
		<h2>Financial history</h2>
		{#if choices.length}<select aria-label="History metric" bind:value={key}>
				{#each choices as m}<option value={m.key}>{m.label}</option>{/each}
			</select>{/if}
	</div>
	{#if metric}
		<p>{metric.hint}</p>
		{#each series as { year, v }}
			<div class="bar">
				<span>{year}</span>
				<div class="track">
					<div class:loss={v != null && v < 0} style:width={(Math.abs(v ?? 0) / max) * 100 + '%'}></div>
				</div>
				<b>{format(v, metric.unit, company.currency)}</b>
			</div>
			{#if metric.key === 'total_revenue' && annual(company, year).growth != null}
				<small>
					Sales {format(annual(company, year).growth, '%')} YoY · Net margin {format(
						annual(company, year).margin,
						'%',
					)}
				</small>
			{/if}
		{/each}
	{:else}<p>No annual figures available.</p>{/if}
</section>

{#if company.quarters?.length}
	<section>
		<h2>Quarterly history</h2>
		<p>
			Newest first. Q−1 means one reporting period before the latest quarter. Monetary figures in {company.currency ??
				'the reported currency'}.
		</p>
		<div class="scroll">
			<table>
				<thead>
					<tr><th>Period</th><th>Sales</th><th>Profit</th><th>Net margin</th><th>Free cash flow</th></tr>
				</thead>
				<tbody>
					{#each company.quarters as q}
						<tr>
							<td>{q.period ?? '—'}</td>
							<td>{format(q.total_revenue ?? null, 'money')}</td>
							<td>{format(q.net_income ?? null, 'money')}</td>
							<td>
								{format(
									q.net_income != null && q.total_revenue != null && q.total_revenue > 0
										? (q.net_income / q.total_revenue) * 100
										: null,
									'%',
								)}
							</td>
							<td>{format(q.free_cash_flow ?? null, 'money')}</td>
						</tr>{/each}
				</tbody>
			</table>
		</div>
	</section>
{/if}

<style>
	.scroll {
		overflow: auto;
		max-height: 380px;
	}
	table {
		width: 100%;
		font: 12px var(--font-mono);
		white-space: nowrap;
	}
	td,
	th {
		text-align: right;
		padding: 10px;
		border-bottom: 1px solid var(--border);
	}
	th {
		position: sticky;
		top: 0;
		background: var(--bg-surface);
	}
	td:first-child,
	th:first-child {
		text-align: left;
	}

	.event b {
		color: var(--accent);
		font: 12px var(--font-mono);
		padding-right: 12px;
	}
	section {
		padding: 20px;
		background: var(--bg-surface);
		border: 1px solid var(--border);
		border-radius: 12px;
		margin: 18px 0;
	}
	p {
		margin: 10px 0;
		color: var(--text-secondary);
		line-height: 1.7;
		max-width: 85ch;
	}
	.head,
	.facts {
		display: flex;
		align-items: center;
		gap: 16px;
		flex-wrap: wrap;
		justify-content: space-between;
	}
	.facts {
		justify-content: start;
		gap: 28px;
		margin-top: 12px;
		font-weight: 600;
	}
	small {
		display: block;
		color: var(--text-muted);
		font-weight: 400;
	}
	.bar {
		display: grid;
		grid-template-columns: 45px 1fr auto;
		align-items: center;
		gap: 8px;
		font: 12px var(--font-mono);
		margin: 18px 0 5px;
	}
	.track {
		background: var(--bg-hover);
		height: 9px;
		border-radius: 4px;
	}
	.track div {
		height: 100%;
		background: var(--accent);
		border-radius: 4px;
	}
	.track .loss {
		background: var(--negative);
	}
	b {
		min-width: 115px;
		text-align: right;
	}
</style>
