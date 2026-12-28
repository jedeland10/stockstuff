import { valid } from './valuation.ts';

export const cashLabels = {
	fcf: 'Free cash flow',
	fcfps: 'Free cash flow per share',
	ncfo: 'Operating cash flow',
	capex: 'Capital expenditure',
	ncfi: 'Investing cash flow',
	ncff: 'Financing cash flow',
	ncf: 'Net change in cash',
	fcfMargin: 'Free cash flow margin',
};
export type CashMetric = keyof typeof cashLabels;
export type CashRow = Partial<Record<CashMetric, number>> & {
	period?: string | null;
	year?: string;
	quarter?: string;
	offset?: number;
	summed?: boolean;
	source: 'statement' | 'archive';
};
export type CashSource = { url: string; observed: string; stale?: boolean };
export type CashReport = {
	id: string;
	currency: string | null;
	ttm: (CashRow & { previousFcf?: number; change?: number | null }) | null;
	annual: CashRow[];
	quarters: CashRow[];
	sources: Partial<Record<'annual' | 'quarterly', CashSource>>;
	warnings: string[];
};
export type Frequency = 'annual' | 'quarters';
export function cashUnit(key: CashMetric) {
	return key === 'fcfps' ? 'price' : key === 'fcfMargin' ? '%' : 'money';
}
export function annualChange(row: CashRow, rows: CashRow[]) {
	if (!row.year || !valid(row.fcf)) return null;
	const prev = rows.find(
		(p) => p.year === String(Number(row.year) - 1) && p.quarter === row.quarter && p.source === row.source,
	);
	return prev && valid(prev.fcf) && prev.fcf > 0 ? (row.fcf / prev.fcf - 1) * 100 : null;
}
export function cashTablePeriod(row: CashRow) {
	if (row.quarter) return row.quarter + ' ' + row.year;
	if (row.year) return 'FY ' + row.year;
	return row.period || 'Quarter';
}
export function cashSeries(reports: CashReport[], freq: Frequency, key: CashMetric, limit: number) {
	const currency = reports[0]?.currency;
	const series = reports.filter(
		(r) => key === 'fcfMargin' || r === reports[0] || (currency && currency === r.currency),
	);
	// Offsets such as Q−1 are meaningful within a listing only. A shared
	// chart needs a known quarter end for each observation.
	const byOffset =
		freq === 'quarters' && reports.length === 1 && series[0].quarters.some((q) => q.offset != null);
	const maps = series.map((report) => {
		const points = new Map<string, number | null>();
		for (const row of report[freq]) {
			const period = freq === 'annual' ? row.year : byOffset ? String(row.offset) : row.period;
			if (!period || (!byOffset && freq === 'quarters' && !/^\d{4}-\d{2}-\d{2}$/.test(period))) continue;
			points.set(period, row[key] ?? null);
		}
		return { id: report.id, points };
	});
	const periods = [...new Set(maps.flatMap((r) => [...r.points.keys()]))].sort();
	let keys: string[];
	if (!periods.length) keys = [];
	else if (byOffset) {
		const n = Math.min(limit, Math.max(...periods.map(Number)) + 1);
		keys = Array.from({ length: n }, (_, i) => String(n - i - 1));
	} else if (freq === 'annual') {
		const last = Number(periods.at(-1));
		const n = Math.min(limit, last - Number(periods[0]) + 1);
		keys = Array.from({ length: n }, (_, i) => String(last - n + i + 1));
	} else keys = periods.slice(-limit);
	return {
		labels: keys.map((k) => (byOffset ? (k === '0' ? 'Latest' : 'Q−' + k) : k)),
		skipped: reports.length - series.length,
		datasets: maps.map((r) => ({ id: r.id, values: keys.map((k) => r.points.get(k) ?? null) })),
	};
}
