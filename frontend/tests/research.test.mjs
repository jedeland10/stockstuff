import test from 'node:test';
import assert from 'node:assert/strict';
import { annual, compare, format, metrics } from '../src/lib/research.ts';

test('zero sales and missing years are not silently replaced', () => {
	const company = {
		annual: {
			2025: { total_revenue: 0, net_income: -10 },
			2024: { total_revenue: 100 },
			2022: { total_revenue: 200 },
		},
	};
	assert.equal(annual(company, '2025').growth, -100);
	assert.equal(annual(company, '2025').margin, null);
	assert.equal(annual(company, '2024').growth, null);
	assert.equal(format(0, '%'), '0%');
	assert.equal(format(null, 'price'), '—');
});
test('ratios retain negative profit and net cash but reject invalid bases', () => {
	const company = {
		annual: {
			2025: {
				total_revenue: 200,
				net_income: -10,
				free_cash_flow: -15,
				net_debt: -30,
				ebitda: 10,
				total_current_liabilities: 0,
				total_current_assets: 100,
			},
		},
	};
	const current = annual(company, '2025');
	assert.equal(current.margin, -5);
	assert.equal(current.leverage, -3);
	assert.equal(current.conversion, null);
	assert.equal(current.liquidity, null);
});
test('percentage gaps use percentage points and amounts carry currency', () => {
	assert.equal(compare(4, 6, '%', 'SEK', 'FY 2024'), '2 pp below FY 2024.');
	assert.equal(compare(7, 3, 'price', 'SEK', 'A'), '4 SEK above A.');
});
test('every period and KPI pair is unique and explained', () => {
	assert.equal(new Set(metrics.map((m) => m.period + m.key)).size, metrics.length);
	assert.ok(metrics.every((m) => m.hint.length > 20));
});
test('timeline avoids implying a turnaround across gaps', async () => {
	const { milestones } = await import('../src/lib/research.ts');
	const events = milestones({
		currency: 'SEK',
		annual: { 2025: { net_income: 40 }, 2024: { net_income: -10 }, 2022: { net_income: 2 } },
	});
	assert.equal(events.length, 1);
	assert.equal(events[0].year, '2025');
});
test('sales and margin contributions reconcile to the profit change', async () => {
	const { profitBridge } = await import('../src/lib/research.ts');
	const bridge = profitBridge({ total_revenue: 120, margin: 15 }, { total_revenue: 100, margin: 10 });
	assert.deepEqual(bridge, { sales: 2, margin: 6 });
	assert.equal(profitBridge({ total_revenue: 0, margin: null }, { total_revenue: 100, margin: 10 }), null);
});
test('statement comparison separates revisions from new fields, periods and currency changes', async () => {
	const { changedStatements } = await import('../src/lib/research.ts');
	const saved = {
		id: 'a',
		source: 'source',
		currency: 'SEK',
		annual: { 2024: { net_income: 40 } },
		quarterEnd: '2024-Q4',
		quarter: { net_income: 30 },
	};
	const current = {
		...saved,
		annual: { 2024: { net_income: 0, total_revenue: 55 }, 2025: { net_income: 25 } },
		quarterEnd: '2025-Q1',
		quarter: { net_income: 12 },
	};
	assert.deepEqual(changedStatements(saved, current), [
		{ period: 'FY 2024', label: 'Net income', before: 40, after: 0, unit: 'money' },
	]);
	assert.equal(changedStatements(saved, { ...current, currency: 'EUR' }), null);
	assert.equal(changedStatements(saved, { ...current, source: 'another' }), null);
});
