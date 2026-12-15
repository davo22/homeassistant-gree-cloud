// Run with node --test tests/frontend/versati.test.cjs. No browser dependencies.
const { readFileSync } = require('node:fs');
const { join } = require('node:path');
const { test } = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const script = readFileSync(join(__dirname, '../../custom_components/gree_cloud/versati-panel.js'), 'utf8');
const { totals, runtime, esc, delta, curve, electricityPrice } = vm.runInNewContext(
  script + '\n({totals,runtime,esc,delta,curve,electricityPrice})',
  { HTMLElement: class {}, customElements: { get: () => true } }
);
test('calendar slots use the HA timezone, replace statistics and exclude future values', () => {
  const now = Date.parse('2026-11-14T22:30:00Z');
  const stats = [
    { start: now - 86400000, state: 2.4 },
    { start: now, state: 4.1 },
  ];
  const report = {
    received: new Date(now).toISOString(),
    fields: { EleNov: [57, 0, 0, 0, 0, 0, 0, 0, 0, 314, 477, 77, 37, 25, 47, 16] },
  };
  const data = totals(now, 'Europe/Athens', 4.7, report, stats);
  assert.equal(data.daily.length, 15);
  assert.equal(data.daily[1], null);
  assert.equal(data.daily[13], 2.5);
  assert.equal(data.daily[14], 4.7);
  assert.equal(data.yesterday, 2.5);
  assert.equal(data.months[10].count, 7);
  assert.equal(data.months[10].sum.toFixed(1), '103.4');
});
test('day rollover rejects stale data and preserves measured zeros', () => {
  const now = Date.parse('2027-01-01T10:00:00Z');
  const report = { received: '2026-12-31T12:00:00Z', fields: { EleJan: [57] } };
  assert.equal(totals(now, 'UTC', 4.7, report, []).daily[0], null);
  assert.equal(totals(now, 'UTC', 0, null, []).daily[0], 0);
});
test('binary intervals skip gaps and initial on', () => {
  const result = runtime(
    [
      { s: 'on', lu: 0 },
      { s: 'unknown', lu: 10 },
      { s: 'off', lu: 20 },
      { s: 'on', lu: 30 },
    ],
    0,
    40000
  );
  assert.equal(result.known, 30000);
  assert.equal(result.on, 20000);
  assert.equal(result.starts, 1);
});
test('missing samples and mixed units', () => {
  assert.equal(delta(50, 40, '°F', '°F'), 10);
  assert.equal(delta(50, 40, '°C', '°F'), null);
  assert.equal(delta(null, 40, '°C', '°C'), null);
  assert.equal(curve([{ s: 'unknown', lu: 0 }], 0, 60000).filter(Number.isFinite).length, 0);
});
test('escape user and device content', () => {
  assert.ok(!esc('"><img onerror=x>').includes('<'));
});
test('energy unit preferences cannot turn Wh into kWh', () => {
  const read = vm.runInNewContext(script + '\nenergyKwh', {
    HTMLElement: class {},
    customElements: { get: () => true },
  });
  assert.equal(read({ state: '2300', attributes: { unit_of_measurement: 'Wh' } }), 2.3);
  assert.equal(read({ state: '2.3', attributes: { unit_of_measurement: 'kWh' } }), 2.3);
  assert.equal(read({ state: 'unknown', attributes: { unit_of_measurement: 'kWh' } }), null);
  assert.equal(read({ state: '0', attributes: { unit_of_measurement: 'kWh' } }), 0);
  assert.equal(read({ state: '4', attributes: { unit_of_measurement: 'W' } }), null);
});
test('price source respects disabled, fixed zero and live per-kWh units', () => {
  const panel = { price_source: 'entity', price_entity: 'sensor.rate', price: 0.17 };
  const rate = (state, unit) => electricityPrice(panel, {
    'sensor.rate': { state, attributes: { unit_of_measurement: unit } },
  }, 'EUR');
  assert.equal(electricityPrice({ price_source: 'disabled', price: 1 }, {}, 'EUR'), null);
  assert.equal(electricityPrice({ price_source: 'fixed', price: 0 }, {}, 'EUR'), 0);
  assert.equal(rate('0.13'), 0.13);
  assert.equal(rate('0', '€/kWh'), 0);
  assert.equal(rate('0.24', 'EUR/kWh'), 0.24);
  for (const unit of ['W', 'USD/kWh', 'EUR/MWh', 'ct/kWh']) assert.equal(rate('1', unit), null);
  for (const state of ['unavailable', 'unknown', '', 'Infinity']) assert.equal(rate(state), null);
  assert.equal(electricityPrice(panel, {}, 'EUR'), null);
});
