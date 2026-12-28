import test from 'node:test';
import assert from 'node:assert/strict';
import {
	annualComparison,
	valuationContext,
	dcf,
	impliedGrowth,
	defaults,
	dividendValue,
	graham,
	normalizedCash,
	historyWindow,
	cagr,
	percentile,
	position,
	defaultPeers,
	multipleStats,
	inputs,
} from '../src/lib/valuation.ts';
test('valuation explanations compare the same companies on both metrics', () => {
	const firm = (ps, margin) => ({ current: { ps }, annual: { 2025: { margin } } });
	const target = firm(10, 12);
	const peers = [firm(2, 1), firm(4, 3), firm(-1, 500), firm(10, null), firm(6, 5)];
	const result = valuationContext('ps', target, peers);
	assert.equal(result.count, 3);
	assert.equal(result.current, 12);
	assert.equal(result.median, 3);
	assert.equal(result.multipleMedian, 4);
	assert.equal(valuationContext('ps', target, peers.slice(0, 4)).multipleMedian, null);
});
const near = (a, b) => assert.ok(Math.abs(a - b) < 1e-8, String(a) + ' differs from ' + b);
test('a level perpetuity is invariant to the forecast horizon', () => {
	for (const years of [1, 5, 20]) {
		const v = dcf(10, { ...defaults.Base, years, growth: 0, terminal: 0 });
		near(v.value, 100);
		near(v.entry, 80);
		near(v.explicit + v.terminalPV, v.value);
		assert.equal(v.flows.length, years);
	}
});
test('constant growth matches Gordon when starting cash flow is the dividend', () => {
	const a = { ...defaults.Base, growth: 3, terminal: 3 };
	near(dcf(4, a).value, dividendValue(4, a.discount, 3));
	near(dividendValue(4, 10, 3), 4.12 / 0.07);
	near(graham(10, 40), Math.sqrt(9000));
	assert.equal(graham(-1, -1), null);
});
test('reverse DCF recovers the original assumptions across scenarios', () => {
	for (const a of Object.values(defaults)) {
		for (const growth of [-25, 0, 4, 50]) {
			const price = dcf(12, { ...a, growth }).value;
			near(impliedGrowth(price, 12, a), growth);
		}
	}
});
test('invalid inputs never produce misleading values', () => {
	for (const cash of [0, null, undefined, -10, NaN, Infinity]) {
		assert.equal(dcf(cash, defaults.Base), null);
		assert.equal(impliedGrowth(20, cash, defaults.Base), null);
	}
	for (const change of [
		{ terminal: 10 },
		{ terminal: 11 },
		{ years: 1.2 },
		{ growth: -100 },
		{ margin: 100 },
		{ discount: NaN },
	]) {
		assert.equal(dcf(10, { ...defaults.Base, ...change }), null);
	}
	assert.equal(dividendValue(3, 5, 5), null);
	assert.equal(impliedGrowth(0, 5, defaults.Base), null);
	assert.equal(impliedGrowth(1e14, 5, defaults.Base), null);
	assert.equal(cagr(3, -1, 3), null);
});
test('normalized cash uses both percentage inputs once', () => {
	near(normalizedCash(200, { ...defaults.Base, operating: 15, conversion: 70 }), 21);
	assert.equal(normalizedCash(null, defaults.Base), null);
});
test('window uses fiscal years and ignores missing or nonpositive multiples', () => {
	const rows = [
		{ year: '2025', pe: 4 },
		{ year: '2024', pe: 6 },
		{ year: '2021', pe: 8 },
		{ year: '2020', pe: 99 },
	];
	const peers = [-1, null, 8, 10, 12].map((pe) => ({ current: { pe } }));
	const target = { current: { pe: 12 } };
	const stats = multipleStats('pe', historyWindow(rows, 5), { target, peers }, peers);
	assert.equal(stats.historical, 6);
	assert.equal(stats.historicalGap, 100);
	assert.equal(stats.industry, 10);
	assert.equal(stats.count, 3);
	near(stats.peerGap, 20);
	assert.equal(multipleStats('pe', rows.slice(0, 2), { target, peers }, peers.slice(0, 3)).industry, null);
});
test('yield gaps use percentage points even if the median is zero', () => {
	const peers = [0, 0, 1].map((dividendyield) => ({ current: { dividendyield } }));
	const rows = [1, 3, 5].map((dividendyield) => ({ dividendyield }));
	const target = { current: { dividendyield: 2.5 } };
	const stats = multipleStats('dividendyield', rows, { target, peers }, peers);
	assert.equal(stats.peerGap, 2.5);
	assert.equal(stats.historicalGap, -0.5);
	assert.equal(multipleStats('dividendyield', [], { target, peers }, []).peerGap, null);
});
test('percentiles credit ties, invert cost measures and reject tiny samples', () => {
	near(percentile([1, 4, 3, null, 2], 0.25), 1.75);
	near(position(2, [1, 2, 2, 3]), 50);
	near(position(1, [2, 3, 4], true), 100);
	assert.equal(position(1, [1, 2]), null);
	assert.deepEqual(defaultPeers([{ direct: true }, { direct: true }, { direct: true }, { direct: false }]), [
		{ direct: true },
		{ direct: true },
		{ direct: true },
	]);
});
test('cash-flow fallback respects losses, no implicit share count assumptions', () => {
	const c = { current: { close: 120, price_free_cash_flow_ttm: 10 }, annual: {} };
	const history = { rows: [], ttm: { fcfps: -3 } };
	assert.equal(inputs(c, history).fcf, -3);
	assert.equal(inputs(c, { ...history, ttm: {} }).fcf, 12);
	assert.equal(inputs(c, history).salesPerShare, null);
});
test('competitive history uses the selected fiscal year and a changing sample', () => {
	const firm = (debt, previous) => ({ annual: { 2025: { debt }, 2024: { debt: previous } } });
	const peers = [firm(10, 11), firm(20, 21), firm(30, null)];
	const target = firm(15, 9);
	const current = annualComparison(target, peers, 'debt', '2025');
	near(current.rank, 200 / 3);
	assert.equal(current.median, 20);
	assert.equal(current.count, 3);
	const historic = annualComparison(target, peers, 'debt', '2024');
	assert.equal(historic.rank, null);
	assert.equal(historic.count, 2);
	assert.equal(historic.median, null);
	assert.equal(historic.current, 9);
});
test('sales assumption identifies its available share count basis', () => {
	const company = { current: { total_revenue_ttm: 500, total_shares_outstanding: 10 }, annual: {} };
	const history = { rows: [], ttm: { revenue: 600, sharesDiluted: 15 } };
	assert.equal(inputs(company, history).salesPerShare, 40);
	assert.equal(inputs(company, { rows: [], ttm: {} }).salesPerShare, 50);
});
test('reference price uses the matching quote date and preserves an existing snapshot', () => {
	const history = { rows: [], ttm: {}, quote: { price: 8, asOf: '2025-11-04' } };
	const company = { current: {}, annual: {} };
	assert.equal(inputs(company, history).price, 8);
	assert.equal(inputs(company, history).priceDate, '2025-11-04');
	const priced = { ...company, current: { close: 12 }, asOf: '2025-11-03' };
	assert.equal(inputs(priced, history).price, 12);
	assert.equal(inputs(priced, history).priceDate, '2025-11-03');
});
