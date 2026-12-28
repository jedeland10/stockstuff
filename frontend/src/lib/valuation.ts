import type { Company, Values } from './research.ts';
export type Peer = {
	id: string;
	symbol: string;
	venue: string;
	name: string;
	industry: string | null;
	sector: string | null;
	cap: number | null;
	currency: string | null;
	direct?: boolean;
	model: string;
	current: Values;
	annual: Record<string, Values>;
	observed?: string;
	asOf?: string;
};
export type PeerSet = { target: Peer; peers: Peer[] };
export type FiscalRow = {
	year: string;
	period?: string;
	end?: string;
	price?: number;
	providerClose?: number;
	marketcap?: number;
	sharesDiluted?: number;
	epsdil?: number;
	fcf?: number;
	netinc?: number;
	fcfps?: number;
	dps?: number;
	revenue?: number;
	inferredMonth?: boolean;
	derivedPE?: boolean;
	estimatedCap?: boolean;
} & Partial<Record<Multiple, number>>;
export type ValuationData = {
	rows: FiscalRow[];
	quote?: { asOf: string; price: number; current: Values } | null;
	ttm: Partial<FiscalRow>;
	warnings: string[];
	sources: { name: string; url: string }[];
	observed?: string;
	stale?: boolean;
};
export const multiples = {
	pe: 'P/E',
	pb: 'P/B',
	ps: 'P/S',
	evebitda: 'EV / EBITDA',
	pfcf: 'P / FCF',
	dividendyield: 'Dividend yield',
};
export type Multiple = keyof typeof multiples;
export const multipleKeys = Object.keys(multiples) as Multiple[];
export const annualLabels = {
	growth: 'Sales growth',
	epsGrowth: 'EPS growth',
	margin: 'Net margin',
	operating: 'Operating margin',
	ebitda: 'EBITDA margin',
	profitEquity: 'Profit / closing equity',
	cash: 'FCF margin',
	roic: 'ROIC',
	debt: 'Debt / assets',
	leverage: 'Net debt / EBITDA',
	equity: 'Equity ratio',
};
export const labels: Record<string, string> = { ...annualLabels, ...multiples };
export const lowerBetter = (key: string) =>
	['debt', 'leverage', 'pe', 'pb', 'ps', 'evebitda', 'pfcf'].includes(key);
export const unit = (k: string) =>
	k === 'leverage' || (k in multiples && k !== 'dividendyield') ? 'x' : '%';
export function valid(x: unknown): x is number {
	return typeof x === 'number' && Number.isFinite(x);
}
export function positive(x: unknown): x is number {
	return valid(x) && x > 0;
}
export function percentile(input: unknown[], q = 0.5) {
	const a = input.filter(valid).sort((a, b) => a - b);
	if (!a.length || q < 0 || q > 1) return null;
	const i = (a.length - 1) * q;
	return a[Math.floor(i)] + (a[Math.ceil(i)] - a[Math.floor(i)]) * (i % 1);
}
export function position(value: unknown, input: unknown[], lower = false) {
	const a = input.filter(valid);
	if (!valid(value) || a.length < 3) return null;
	const below = a.filter((v) => v < value).length + a.filter((v) => v === value).length / 2;
	return 100 * (lower ? 1 - below / a.length : below / a.length);
}
export function premium(value: unknown, base: unknown) {
	return valid(value) && positive(base) ? (value / base - 1) * 100 : null;
}
export function measure(p: Peer, k: string, year: string) {
	const v = k in multiples ? p.current[k] : p.annual[year]?.[k];
	return valid(v) && (!(k in multiples) || k === 'dividendyield' || v > 0) ? v : null;
}
export function defaultPeers(all: Peer[]) {
	const direct = all.filter((p) => p.direct);
	return (direct.length >= 3 ? direct : all).slice(0, 20);
}
export function annualComparison(target: Peer, peers: Peer[], key: string, year: string) {
	const current = measure(target, key, year);
	const sample = peers.map((p) => measure(p, key, year)).filter(valid);
	const median = sample.length >= 3 ? percentile(sample) : null;
	return { year, current, median, count: sample.length, rank: position(current, sample, lowerBetter(key)) };
}
const drivers = {
	pe: [
		'epsGrowth',
		'Check for temporary gains, restructuring costs and changes in share count. Past EPS growth can differ from what the price implies about future earnings.',
	],
	pb: [
		'profitEquity',
		'Compare how much profit each company earns on its book equity. Write-downs, buybacks and unrecorded intangible assets can change this comparison.',
	],
	ps: [
		'margin',
		'A difference in margins changes how much profit each unit of sales produces. Check pricing, product mix and input costs.',
	],
	evebitda: [
		'ebitda',
		'Compare the investment needed to maintain those margins. EBITDA excludes replacement spending and can mask differences in capital intensity.',
	],
	pfcf: [
		'cash',
		'Check whether working capital or unusually large investments moved cash flow for a single year.',
	],
	dividendyield: [
		'cash',
		'Check whether regular dividends were covered by cash generation. A special distribution or a falling share price can lift yield temporarily.',
	],
} as const;
export function valuationContext(key: Multiple, target: Peer, peers: Peer[]) {
	const [driver, hint] = drivers[key];
	const year = Object.keys(target.annual).sort().at(-1) ?? '';
	const matched = peers.filter((p) => measure(p, key, '') != null && measure(p, driver, year) != null);
	const comparison = annualComparison(target, matched, driver, year);
	return {
		...comparison,
		label: annualLabels[driver],
		hint,
		multipleMedian: matched.length >= 3 ? percentile(matched.map((p) => measure(p, key, ''))) : null,
	};
}
export function historyWindow(rows: FiscalRow[], n: number) {
	const newest = Math.max(...rows.map((r) => +r.year));
	return rows.filter((r) => +r.year > newest - n);
}
export function multipleStats(key: Multiple, rows: FiscalRow[], set: PeerSet, peers: Peer[]) {
	const current = measure(set.target, key, '');
	const sample = rows.map((r) => r[key]).filter(key === 'dividendyield' ? valid : positive);
	const others = peers.map((p) => measure(p, key, '')).filter(valid);
	const historical = sample.length >= 3 ? percentile(sample) : null;
	const industry = others.length >= 3 ? percentile(others) : null;
	const gap = (median: number | null) =>
		key === 'dividendyield' && valid(current) && valid(median) ? current - median : premium(current, median);
	return {
		current,
		historical,
		industry,
		n: sample.length,
		count: others.length,
		rank: position(current, sample),
		historicalGap: gap(historical),
		peerGap: gap(industry),
	};
}
export function cagr(end: unknown, start: unknown, years: number) {
	return positive(end) && positive(start) && years > 0 ? 100 * ((end / start) ** (1 / years) - 1) : null;
}

// All growth and discount inputs are expressed in percentage points.
export type Assumptions = {
	growth: number;
	discount: number;
	terminal: number;
	years: number;
	margin: number;
	operating: number;
	conversion: number;
};
export function normalizedCash(sales: number | null, a: Assumptions) {
	if (!positive(sales) || !positive(a.operating) || !positive(a.conversion)) return null;
	return (sales * a.operating * a.conversion) / 10000;
}
export function dcf(base: number | null, a: Assumptions) {
	if (
		!positive(base) ||
		![a.growth, a.discount, a.terminal, a.margin].every(valid) ||
		!Number.isInteger(a.years) ||
		a.years < 1 ||
		a.years > 30 ||
		a.terminal >= a.discount ||
		a.discount <= 0 ||
		a.growth <= -100 ||
		a.terminal <= -100 ||
		a.margin < 0 ||
		a.margin >= 100
	)
		return null;
	const rate = a.discount / 100,
		g = a.terminal / 100;
	let cash = base;
	const flows = [];
	for (let year = 1; year <= a.years; year++) {
		cash *= 1 + a.growth / 100;
		flows.push({ year, cash, pv: cash / (1 + rate) ** year });
	}
	const terminalPV = (cash * (1 + g)) / (rate - g) / (1 + rate) ** a.years;
	const explicit = flows.reduce((s, f) => s + f.pv, 0);
	const value = explicit + terminalPV;
	return positive(value) ? { value, terminalPV, explicit, flows, entry: value * (1 - a.margin / 100) } : null;
}
export function impliedGrowth(price: number | null, base: number | null, a: Assumptions) {
	if (!positive(price)) return null;
	const value = (growth: number) => dcf(base, { ...a, growth })?.value;
	let lo = -95,
		hi = 200;
	const min = value(lo),
		max = value(hi);
	if (min == null || max == null || min > price || max < price) return null;
	for (let i = 0; i < 70; i++) {
		const mid = (lo + hi) / 2;
		if ((value(mid) ?? 0) < price) lo = mid;
		else hi = mid;
	}
	return (lo + hi) / 2;
}
export function dividendValue(dps: number | null, discount: number, growth: number) {
	return positive(dps) &&
		valid(discount) &&
		valid(growth) &&
		discount > 0 &&
		growth > -100 &&
		growth < discount
		? (dps * (100 + growth)) / (discount - growth)
		: null;
}
export function graham(eps: number | null, book: number | null) {
	return positive(eps) && positive(book) ? Math.sqrt(22.5 * eps * book) : null;
}
export function inputs(company: Company, history: ValuationData) {
	const cur = company.current;
	const year = Object.keys(company.annual).sort().at(-1);
	const latest = company.annual[year ?? ''] ?? {};
	const price = cur.close ?? history.quote?.price ?? null;
	const priceDate = cur.close == null ? history.quote?.asOf : company.asOf;
	const perShare = history.ttm.fcfps;
	const annual = history.rows.find((r) => r.year === year)?.fcfps;
	const fcf = valid(perShare)
		? perShare
		: positive(price) && positive(cur.price_free_cash_flow_ttm)
			? price / cur.price_free_cash_flow_ttm
			: (annual ?? null);
	const cashSource = valid(perShare)
		? 'Trailing free cash flow per diluted share'
		: positive(price) && positive(cur.price_free_cash_flow_ttm)
			? 'Price divided by trailing P/FCF'
			: valid(annual)
				? 'FY ' + year + ' free cash flow per diluted share'
				: 'No reported cash flow per share';
	const dps =
		history.ttm.dps ??
		latest.dividend ??
		(positive(price) && positive(cur.dividends_yield_current)
			? (price * cur.dividends_yield_current) / 100
			: null);
	const book =
		cur.book_value_per_share_fq ??
		(valid(latest.total_equity) && positive(latest.shares) ? latest.total_equity / latest.shares : null);
	const eps =
		cur.earnings_per_share_diluted_ttm ?? history.ttm.epsdil ?? latest.earnings_per_share_diluted ?? null;
	const reportedSales = positive(history.ttm.revenue) && positive(history.ttm.sharesDiluted);
	const salesPerShare = reportedSales
		? history.ttm.revenue! / history.ttm.sharesDiluted!
		: positive(cur.total_revenue_ttm) && positive(cur.total_shares_outstanding)
			? cur.total_revenue_ttm / cur.total_shares_outstanding
			: null;
	const salesSource = reportedSales
		? 'Trailing sales per diluted share'
		: salesPerShare != null
			? 'Trailing sales per current share outstanding'
			: 'No sales figures available';
	return { price, priceDate, fcf, cashSource, dps, book, eps, salesPerShare, salesSource };
}
export const defaults: Record<string, Assumptions> = {
	Bear: { operating: 8, conversion: 50, growth: 0, discount: 12, terminal: 1, years: 10, margin: 20 },
	Base: { operating: 12, conversion: 65, growth: 5, discount: 10, terminal: 2, years: 10, margin: 20 },
	Bull: { operating: 16, conversion: 75, growth: 9, discount: 8, terminal: 2.5, years: 10, margin: 20 },
};
