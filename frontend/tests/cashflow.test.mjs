import test from 'node:test';
import assert from 'node:assert/strict';
import { annualChange, cashSeries, cashUnit, cashTablePeriod } from '../src/lib/cashflow.ts';

const row = (year, fcf, extra = {}) => ({ year, fcf, source: 'statement', ...extra });
const report = (id, annual, currency = 'SEK', quarters = []) => ({
	id,
	currency,
	annual,
	quarters,
	ttm: { fcf: 999 },
});
test('annual chart preserves gaps, zero and losses, keeping trailing values out', () => {
	const a = report('A', [row('2025', 10), row('2023', -5), row('2021', 99)]);
	const b = report('B', [row('2025', 0), row('2024', 7)]);
	const result = cashSeries([a, b], 'annual', 'fcf', 3);
	assert.deepEqual(result.labels, ['2023', '2024', '2025']);
	assert.deepEqual(
		result.datasets.map((d) => d.values),
		[
			[-5, null, 10],
			[null, 7, 0],
		],
	);
	assert.deepEqual(cashSeries([], 'annual', 'fcf', 5).datasets, []);
});
test('cash amounts and per-share figures stay in one currency, margins can be compared', () => {
	const a = report('A', [row('2025', 10, { fcfMargin: 12 })]);
	const b = report('B', [row('2025', 15, { fcfMargin: 13 })], 'EUR');
	for (const key of ['fcf', 'fcfps', 'ncfo', 'capex', 'ncfi', 'ncff', 'ncf']) {
		const series = cashSeries([a, b], 'annual', key, 5);
		assert.equal(series.skipped, 1);
		assert.deepEqual(
			series.datasets.map((d) => d.id),
			['A'],
		);
	}
	const result = cashSeries([a, b], 'annual', 'fcfMargin', 5);
	assert.deepEqual(
		result.datasets.map((d) => d.values),
		[[12], [13]],
	);
	assert.equal(cashUnit('fcfMargin'), '%');
	assert.equal(cashUnit('fcfps'), 'price');
	assert.equal(cashUnit('capex'), 'money');
});
test('a quarterly change needs the same prior quarter, source and a positive base', () => {
	const target = row('2025', 10, { quarter: 'Q3' });
	const prior = row('2024', 8, { quarter: 'Q3' });
	assert.equal(annualChange(target, [row('2024', 5, { quarter: 'Q4' }), prior]), 25);
	assert.equal(annualChange(target, [{ ...prior, source: 'archive' }]), null);
	assert.equal(annualChange(target, [{ ...prior, fcf: 0 }]), null);
	assert.equal(annualChange(target, [{ ...prior, year: '2023' }]), null);
	assert.equal(annualChange(row('2025', -10), [row('2024', 10)]), -200);
	assert.equal(cashTablePeriod(prior), 'Q3 2024');
});
test('undated quarter offsets are only displayed for a single listing', () => {
	const a = report('A', [], 'SEK', [
		{ period: '2025-03-31', offset: 0, fcf: 3 },
		{ period: 'Q−2', offset: 2, fcf: 1 },
	]);
	const b = report('B', [], 'SEK', [
		{ period: '2025-03-31', fcf: 10 },
		{ period: '2024-12-31', fcf: 7 },
	]);
	const single = cashSeries([a], 'quarters', 'fcf', 4);
	assert.deepEqual(single.labels, ['Q−2', 'Q−1', 'Latest']);
	assert.deepEqual(single.datasets[0].values, [1, null, 3]);
	const multi = cashSeries([a, b], 'quarters', 'fcf', 4);
	assert.deepEqual(multi.labels, ['2024-12-31', '2025-03-31']);
	assert.deepEqual(
		multi.datasets.map((d) => d.values),
		[
			[null, 3],
			[7, 10],
		],
	);
});
