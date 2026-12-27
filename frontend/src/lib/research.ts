export type Listing = {
	id: string;
	name: string;
	symbol: string;
	venue: string;
	currency: string | null;
	industry: string | null;
	sector: string | null;
	cap: number | null;
};
export type Values = Record<string, number | null>;
export type Company = Listing & {
	priorInputs?: { id: number; year: string; fields: string[] };
	health?: Health;
	observation?: number;
	observedAt?: string;
	archiveError?: boolean;
	archived?: boolean;
	fiscalEnd?: string | null;
	earningsDate?: string | null;
	quarters?: { period: string; total_revenue?: number; net_income?: number; free_cash_flow?: number }[];

	benchmarks?: Record<string, { value: number; n: number }>;
	current: Values;
	annual: Record<string, Values>;
	quarter: Values;
	quarterEnd: string | null;
	asOf: string | null;
	source: string;
	description?: string;
};
export type Profile = { facts: Record<string, string>; description: string; source: string };
export type Story = { title: string; source: string; date: string; url: string };

export async function research<T>(path = '', signal?: AbortSignal): Promise<T> {
	const res = await fetch('/api/research' + path, { signal });
	if (!res.ok) throw new Error('Research unavailable');
	return res.json();
}

export const venues: Record<string, string> = {
	OMXSTO: 'Stockholm',
	NGM: 'NGM',
	XSAT: 'Spotlight',
	LOCAL: 'Saved · Yahoo Finance',
};
export const years = (company: Company) => Object.keys(company.annual).sort().reverse();
export const eps = 'earnings_per_share_diluted';
export function ratio(a: number | null, b: number | null, scale = 1) {
	return a != null && b != null && b > 0 ? (a / b) * scale : null;
}
export function annual(c: Company, year: string): Values {
	const v = c.annual[year] ?? {};
	const last = c.annual[String(Number(year) - 1)] ?? {};
	const sales = ratio(v.total_revenue, last.total_revenue);
	const threeYears = ratio(v.total_revenue, c.annual[String(+year - 3)]?.total_revenue);
	return {
		...v,
		cagr: threeYears != null && threeYears >= 0 ? (Math.cbrt(threeYears) - 1) * 100 : null,
		ebitdaMargin: ratio(v.ebitda, v.total_revenue, 100),
		researchIntensity:
			v.research_and_dev == null ? null : ratio(Math.abs(v.research_and_dev), v.total_revenue, 100),
		debtRatio: ratio(v.total_debt, v.total_assets, 100),
		growth: sales == null ? null : (sales - 1) * 100,
		gross: ratio(v.gross_profit, v.total_revenue, 100),
		operating: ratio(v.oper_income, v.total_revenue, 100),
		margin: ratio(v.net_income, v.total_revenue, 100),
		fcfMargin: ratio(v.free_cash_flow, v.total_revenue, 100),
		conversion: ratio(v.free_cash_flow, v.net_income, 100),
		equity: ratio(v.total_equity, v.total_assets, 100),
		leverage: ratio(v.net_debt, v.ebitda),
		liquidity: ratio(v.total_current_assets, v.total_current_liabilities),
		turnover: ratio(v.total_revenue, v.total_assets),
	};
}

type Unit = 'money' | 'price' | '%' | 'x' | 'count';
export type Metric = {
	key: string;
	label: string;
	unit: Unit;
	hint: string;
	group: string;
	period: 'current' | 'annual' | 'quarter';
};
type Definition = [string, string, Unit, string];
const metrics: Metric[] = [];
function add(period: Metric['period'], group: string, rows: Definition[]) {
	for (const [key, label, unit, hint] of rows) metrics.push({ key, label, unit, hint, group, period });
}
add('current', 'Market', [
	[
		'close',
		'Share price',
		'price',
		'A split can change the price per share without changing the value of the business. Check the share count alongside price.',
	],
	[
		'change',
		'Day change',
		'%',
		'Compare the last session with the market and check the timing of company announcements.',
	],
	['Perf.W', 'One week', '%', 'An earnings release or thin trading can dominate a short return window.'],
	[
		'Perf.1M',
		'One month',
		'%',
		'Check whether peers moved together. A shared move can point to sector news.',
	],
	[
		'Perf.Y',
		'One year',
		'%',
		'Compare price performance with profit growth to see whether investors changed the multiple they pay.',
	],
	[
		'market_cap_basic',
		'Market value',
		'money',
		'Price and shares outstanding drive market value. Issuance can raise it even at a flat price.',
	],
	[
		'enterprise_value_current',
		'Enterprise value',
		'money',
		'Compare this with market value. Debt usually widens the gap and cash offsets it.',
	],
	[
		'total_shares_outstanding',
		'Shares outstanding',
		'count',
		'New issues and buybacks change each share’s claim on earnings. Check for multiple share classes.',
	],
	[
		'beta_1_year',
		'Beta · 1 year',
		'x',
		'A beta above one indicates greater historical sensitivity to market moves. Thin trading may distort the estimate.',
	],
]);
add('current', 'Valuation', [
	[
		'price_earnings_ttm',
		'P/E',
		'x',
		'Price per unit of trailing earnings. A high multiple can reflect growth expectations or temporarily depressed earnings. Check margins.',
	],
	[
		'price_book_fq',
		'P/B',
		'x',
		'Price relative to book equity. Compare ROE and check for internally developed assets absent from book value.',
	],
	[
		'price_sales_current',
		'P/S',
		'x',
		'Price relative to sales. Companies retaining more profit per unit of sales may support a higher multiple.',
	],
	[
		'enterprise_value_ebitda_ttm',
		'EV / EBITDA',
		'x',
		'Enterprise value per unit of trailing EBITDA. Check capital spending because EBITDA excludes depreciation.',
	],
	[
		'price_free_cash_flow_ttm',
		'P / free cash flow',
		'x',
		'Heavy investment can reduce free cash flow and temporarily lift this multiple. Check capex.',
	],
	[
		'dividends_yield_current',
		'Dividend yield',
		'%',
		'Yield can rise after a price fall. Check whether recurring free cash flow covers distributions.',
	],
	[
		'book_value_per_share_fq',
		'Book value per share',
		'price',
		'Retained earnings can build equity per share. Write-downs can reduce it.',
	],
]);
add('current', 'Profitability & growth', [
	[
		'total_revenue_ttm',
		'Sales · trailing year',
		'money',
		'Volume, pricing, exchange rates and acquisitions can each change reported sales.',
	],
	[
		'total_revenue_yoy_growth_ttm',
		'Sales growth · trailing YoY',
		'%',
		'Compare with annual sales growth. A divergence can indicate recent acceleration, currency changes or a base effect.',
	],
	[
		'earnings_per_share_diluted_ttm',
		'Diluted EPS · trailing year',
		'price',
		'Compare earnings with share count. Buybacks may lift EPS even when profit is flat.',
	],
	[
		'gross_margin_ttm',
		'Gross margin · trailing',
		'%',
		'Pricing and input costs influence the share of sales left after direct costs.',
	],
	[
		'operating_margin_ttm',
		'Operating margin · trailing',
		'%',
		'Compare with gross margin to assess overhead, research and selling costs.',
	],
	[
		'net_margin_ttm',
		'Net margin · trailing',
		'%',
		'A gap below operating margin can reflect interest expense, tax or exceptional charges.',
	],
	[
		'return_on_equity',
		'ROE',
		'%',
		'High returns on equity may reflect a small equity base. Compare ROA and debt to equity.',
	],
	[
		'return_on_assets',
		'ROA',
		'%',
		'Asset-heavy businesses often earn less per unit of assets. Compare with peers using similar business models.',
	],
	[
		'current_ratio',
		'Current ratio',
		'x',
		'Current assets divided by current liabilities. Below one, inspect operating cash flow and refinancing needs.',
	],
	[
		'quick_ratio',
		'Quick ratio',
		'x',
		'A large gap below the current ratio can indicate reliance on inventory to meet obligations.',
	],
	[
		'debt_to_equity',
		'Debt / equity',
		'x',
		'Debt relative to book equity. Borrowing and equity write-downs can both push it up.',
	],
]);
add('current', 'Profitability & growth', [
	[
		'return_on_invested_capital',
		'ROIC',
		'%',
		'Return on invested capital measures operating returns relative to capital committed. New capacity can dilute returns before it produces sales.',
	],
]);
const income: Definition[] = [
	[
		'receivables_turnover',
		'Receivables turnover',
		'x',
		'Sales divided by average receivables. Slower turnover can reflect longer payment terms or collection delays.',
	],
	[
		'return_on_invested_capital',
		'Return on invested capital',
		'%',
		'Compare operating returns on capital with prior periods. Expansion can raise the capital base before profits respond.',
	],
	[
		'research_and_dev',
		'Research & development',
		'money',
		'Check whether development costs are expensed or capitalised before comparing spending between companies.',
	],
	[
		'total_revenue',
		'Revenue',
		'money',
		'Compare pricing, sales volume and acquisitions with the prior period. Currency translation can affect sales abroad.',
	],
	[
		'gross_profit',
		'Gross profit',
		'money',
		'Revenue less direct costs. Compare with revenue growth to identify changes in unit economics.',
	],
	[
		'oper_income',
		'Operating income',
		'money',
		'If this trails gross profit growth, check overhead, wages and depreciation.',
	],
	[
		'ebitda',
		'EBITDA',
		'money',
		'Compare earnings before interest, tax, depreciation and amortisation with cash flow to assess reinvestment needs.',
	],
	[
		'pretax',
		'Pre-tax profit',
		'money',
		'Financing costs and investment gains can explain the gap to operating income.',
	],
	[
		'net_income',
		'Net income',
		'money',
		'Compare with operating income to isolate potential interest, tax or exceptional effects.',
	],
	[
		eps,
		'EPS',
		'price',
		'Profit per share. Share issues may dilute earnings. The scanner uses diluted EPS. Spotlight and saved statements may report basic EPS.',
	],
	[
		'dividend',
		'Dividend per share',
		'price',
		'Compare dividends with earnings per share to assess how much profit is distributed.',
	],
];
const balance: Definition[] = [
	[
		'total_liabilities',
		'Liabilities',
		'money',
		'Compare all obligations to financial debt. Supplier balances and provisions can widen the difference.',
	],
	[
		'total_assets',
		'Assets',
		'money',
		'Investment or acquisitions can expand the asset base. Check whether sales increased alongside it.',
	],
	[
		'total_equity',
		'Equity',
		'money',
		'Retained profit and new share issues build equity. Losses and distributions reduce it.',
	],
	[
		'total_debt',
		'Debt',
		'money',
		'Compare debt with cash and EBITDA to assess how borrowing changed relative to operating resources.',
	],
	[
		'net_debt',
		'Net debt',
		'money',
		'Negative net debt indicates net cash. Cash depletion can increase net debt without new borrowing.',
	],
	[
		'cash_n_equivalents',
		'Cash & equivalents',
		'money',
		'Borrowing and equity issuance can increase cash even if operations consume it.',
	],
	[
		'total_current_assets',
		'Current assets',
		'money',
		'Inventory or slower customer payments can tie up working capital.',
	],
	[
		'total_current_liabilities',
		'Current liabilities',
		'money',
		'Short-term borrowing and supplier payment timing can change near-term obligations.',
	],
	[
		'goodwill',
		'Goodwill',
		'money',
		'Acquisition premiums create goodwill. Check the assumptions behind impairment tests.',
	],
	[
		'intangibles',
		'Intangible assets',
		'money',
		'Capitalised development and acquired rights can increase this balance.',
	],
	[
		'fixed',
		'Fixed assets',
		'money',
		'New investment increases the balance while depreciation and disposals can reduce it.',
	],
	[
		'long_term',
		'Long-term liabilities',
		'money',
		'Check maturity schedules and lease commitments to assess future payments.',
	],
	['shares', 'Reported shares', 'count', 'Issuance or a split can explain changes in per-share figures.'],
];
add('annual', 'Income statement', income);
add('annual', 'Balance sheet', balance);
const cashflow: Definition[] = [
	[
		'total_cash_dividends_paid',
		'Cash dividends paid',
		'money',
		'Compare cash distributions with free cash flow. Borrowing or existing cash may fund a shortfall.',
	],
	[
		'cash_f_operating_activities',
		'Operating cash flow',
		'money',
		'Compare with net income. Receivables and inventory growth can delay cash collection.',
	],
	[
		'capital_expenditures',
		'Capital expenditure',
		'money',
		'An outflow can reflect maintenance or expansion. Check management’s investment plans.',
	],
	[
		'free_cash_flow',
		'Free cash flow',
		'money',
		'Investment and working capital can absorb cash even in profitable years. Compare operating cash flow and capex.',
	],
];
add('annual', 'Cash flow', cashflow);
add('annual', 'Calculated ratios', [
	[
		'cagr',
		'3-year sales CAGR',
		'%',
		'Compound annual sales growth over three years. Compare with the last year to see whether growth accelerated or slowed.',
	],
	[
		'ebitdaMargin',
		'EBITDA margin',
		'%',
		'EBITDA divided by sales. Compare with operating margin to assess the effect of depreciation and amortisation.',
	],
	[
		'researchIntensity',
		'R&D / sales',
		'%',
		'Absolute research expense as a share of sales. Product development cycles can influence this ratio.',
	],
	[
		'debtRatio',
		'Debt / assets',
		'%',
		'Total debt divided by assets. Borrowing to acquire assets can increase this share.',
	],
	[
		'growth',
		'Revenue growth',
		'%',
		'Revenue change from the previous fiscal year. Check pricing, volumes and acquired sales.',
	],
	[
		'gross',
		'Gross margin',
		'%',
		'Gross profit divided by revenue. Pricing, product mix and input costs can change this margin.',
	],
	[
		'operating',
		'Operating margin',
		'%',
		'Operating income divided by revenue. Fixed costs spread over higher sales can lift this margin.',
	],
	[
		'margin',
		'Net margin',
		'%',
		'Net income divided by revenue. Compare with gross margin to distinguish direct costs from overhead, interest and tax.',
	],
	[
		'fcfMargin',
		'Free cash flow margin',
		'%',
		'Free cash flow divided by revenue. Capital investment or working capital needs may reduce this share.',
	],
	[
		'conversion',
		'Cash conversion',
		'%',
		'Free cash flow divided by positive net income. Below 100%, check investment and working capital.',
	],
	[
		'equity',
		'Equity ratio',
		'%',
		'Equity divided by assets. Borrowing to finance expansion can lower this ratio.',
	],
	[
		'leverage',
		'Net debt / EBITDA',
		'x',
		'Higher net borrowing or falling EBITDA increases leverage. A negative value indicates net cash.',
	],
	[
		'liquidity',
		'Year-end current ratio',
		'x',
		'Current assets divided by current liabilities. Seasonal stocking can inflate the year-end figure.',
	],
	[
		'turnover',
		'Asset turnover',
		'x',
		'Revenue divided by closing assets. New capacity can reduce turnover until sales catch up.',
	],
]);
add('quarter', 'Latest quarter', [
	[
		'total_revenue_yoy_growth',
		'Quarterly revenue growth · YoY',
		'%',
		'Compare against the same quarter last year to reduce seasonality. Contract timing can still shift sales across quarters.',
	],
	...income,
	...balance,
	...cashflow,
]);
export { metrics };

export function format(value: number | null, unit: Unit, currency: string | null = null) {
	if (value == null || !Number.isFinite(value)) return '—';
	const money = unit === 'money' || unit === 'price';
	const compact = (unit === 'money' || unit === 'count') && Math.abs(value) >= 10000;
	const num = value.toLocaleString('en-GB', {
		notation: compact ? 'compact' : 'standard',
		maximumFractionDigits: Math.abs(value) < 0.1 ? 5 : 2,
	});
	return num + (unit === '%' ? '%' : unit === 'x' ? '×' : money && currency ? ' ' + currency : '');
}
export function compare(value: number, base: number, unit: Unit, currency: string | null, reference: string) {
	const delta = value - base;
	if (unit === 'x' && base > 0 && value >= 0 && delta !== 0)
		return (
			format(Math.abs(delta / base) * 100, '%') +
			(delta > 0 ? ' higher than ' : ' lower than ') +
			reference +
			'.'
		);
	const gap =
		unit === '%' ? format(Math.abs(delta), 'price') + ' pp' : format(Math.abs(delta), unit, currency);
	return delta === 0
		? 'Equal to ' + reference + '.'
		: gap + (delta > 0 ? ' above ' : ' below ') + reference + '.';
}

// Compare consecutive fiscal years only. These are statement observations,
// separate from corporate events reported in the issuer profile.
export function milestones(c: Company) {
	const dates = years(c);
	const events: { year: string; text: string }[] = [];
	for (const year of dates) {
		const v = annual(c, year);
		const prior = c.annual[String(+year - 1)];
		if (!prior) continue;
		if (v.net_income != null && prior.net_income != null) {
			if (v.net_income > 0 && prior.net_income < 0)
				events.push({
					year,
					text: 'A loss turned into a profit of ' + format(v.net_income, 'money', c.currency) + '.',
				});
			if (v.net_income < 0 && prior.net_income > 0)
				events.push({
					year,
					text: 'A profit turned into a loss of ' + format(-v.net_income, 'money', c.currency) + '.',
				});
		}
		if (
			v.free_cash_flow != null &&
			prior.free_cash_flow != null &&
			v.free_cash_flow * prior.free_cash_flow < 0
		)
			events.push({
				year,
				text:
					'Free cash flow turned ' +
					(v.free_cash_flow > 0 ? 'positive' : 'negative') +
					' at ' +
					format(v.free_cash_flow, 'money', c.currency) +
					'.',
			});
	}
	const growth = dates
		.map((year) => ({ year, value: annual(c, year).growth }))
		.filter((d) => d.value != null);
	const swing = growth.sort((a, b) => Math.abs(b.value!) - Math.abs(a.value!))[0];
	if (swing?.value)
		events.push({
			year: swing.year,
			text: 'Largest annual sales change in the available history, ' + format(swing.value, '%') + '.',
		});
	return events.sort((a, b) => +b.year - +a.year).slice(0, 6);
}

// Exact two-factor bridge. Attribute the interaction to the change in margin.
export function profitBridge(current: Values, previous: Values) {
	if (
		current.total_revenue == null ||
		previous.total_revenue == null ||
		current.margin == null ||
		previous.margin == null
	)
		return null;
	return {
		sales: ((current.total_revenue - previous.total_revenue) * previous.margin) / 100,
		margin: (current.total_revenue * (current.margin - previous.margin)) / 100,
	};
}

export type Evidence = { label: string; value: number | null; previous: number | null; unit: string };
export type Finding = { title: string; reason: string; evidence: Evidence[] };
export type Signal = Finding & { severity: 'High' | 'Watch' | 'Positive'; period: string };
export type Health = {
	version: string;
	year: string | null;
	prior: string | null;
	score: number | null;
	coverage: number;
	model: string;
	groups: {
		name: string;
		weight: number;
		used: number;
		score: number | null;
		factors: {
			label: string;
			value: number | null;
			unit: string;
			low: number;
			high: number;
			points: number | null;
		}[];
	}[];
	findings: Finding[];
	signals: Signal[];
	checks: { title: string; available: boolean }[];
	metrics: Record<string, Values>;
};
export type Observation = {
	id: number;
	observed_at: string;
	year: string | null;
	score: number | null;
	coverage: number;
	currency: string | null;
	signals: number;
	model_version: string;
};

// Compare actual reported values in overlapping periods. New coverage and
// recomputed ratios are not revisions to an issuer's statements.
export function changedStatements(saved: Company, current: Company) {
	if (
		saved.id !== current.id ||
		saved.source !== current.source ||
		!saved.currency ||
		saved.currency !== current.currency
	)
		return null;
	const changes: { period: string; label: string; before: number; after: number; unit: Unit }[] = [];
	function changesFor(period: string, kind: 'annual' | 'quarter', before: Values, after: Values) {
		for (const metric of metrics) {
			if (metric.period !== kind) continue;
			const oldValue = before[metric.key],
				newValue = after[metric.key];
			if (oldValue != null && newValue != null && oldValue !== newValue)
				changes.push({ period, label: metric.label, before: oldValue, after: newValue, unit: metric.unit });
		}
	}
	for (const year of years(saved)) {
		if (current.annual[year]) changesFor('FY ' + year, 'annual', saved.annual[year], current.annual[year]);
	}
	if (saved.quarterEnd && saved.quarterEnd === current.quarterEnd)
		changesFor(saved.quarterEnd, 'quarter', saved.quarter, current.quarter);
	return changes;
}
