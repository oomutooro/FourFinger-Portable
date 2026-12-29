'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ctx = { window: {} };
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../trial/strategy_stats.js'), 'utf8'), ctx);
const { dataset, select, metrics } = ctx.window.strategyStats;
const start = 1800000000;
function testCase() {
  const closed = Array.from({ length: 10 }, (_, i) => ({
    symbol: 'ETH',
    agent: 'trend',
    condition: 'Range',
    entry_time: start + i * 25000,
    exit_time: start + i * 25000 + 60,
    pnl: 1,
    qty: 1,
    cost: 100,
    entry: 99.9,
    exit: 101.1,
  }));
  const live = {
    start,
    at: start + 300000,
    monitor: { coins: ['ETH'] },
    books: { M5: { closed, pos: {} } },
  };
  const report = {
    version: 1,
    series: [
      {
        symbol: 'ETH',
        frame: 'M5',
        group: 'Crypto',
        start,
        until: start,
        unfinished: [],
        labels: {},
        trades: Array.from({ length: 30 }, (_, i) => [
          'trend',
          'Range',
          start - 30000 + i * 300,
          start - 29900 + i * 300,
          0.01,
          'Exit',
          100,
          101,
        ]),
      },
    ],
  };
  return { report, live, closed };
}
test('cost-filter evidence stays separate from older trades and the original history', () => {
  const { report, live, closed } = testCase();
  report.screen = 'room-v1';
  report.series[0].baseline = report.series[0].trades.slice(0, 5);
  closed[0].cost_screen = 'room-v1';
  const result = select(dataset(report, live), {});
  assert.equal(result.baseline.length, 5);
  assert.equal(result.history.length, 30);
  assert.equal(result.paper.length, 10);
  assert.equal(result.forward.length, 1);
  assert.equal(result.cells[0].p.count, 1);
  assert.ok(!result.cells[0].enough);
});

test('evidence requires all thresholds in the same instrument, frame, strategy and condition', () => {
  const { report, live, closed } = testCase();
  const match = () =>
    select(dataset(report, live), { agent: 'trend', condition: 'Range', frame: 'M5', symbol: 'ETH' })
      .cells[0];
  assert.ok(match().positive);
  closed[0].pnl = -20;
  assert.ok(match().enough);
  assert.ok(!match().positive);
  closed[0].condition = 'Rising';
  assert.ok(!match().enough);
  closed[0].condition = 'Range';
  for (const [i, t] of closed.entries()) t.entry_time = start + i;
  assert.equal(match().p.days, 1);
  assert.ok(!match().enough);
});
test('isolates the current trial, ignores duplicate and future fills and keeps open positions separate', () => {
  const { report, live, closed } = testCase();
  live.books.M5.pos.ETH = { symbol: 'ETH', agent: 'trend', entry_time: live.at };
  closed.push(closed[1], { ...closed[0], entry_time: live.at, exit_time: live.at + 60 });
  report.series[0].trades.push(report.series[0].trades[0]);
  const all = dataset(report, live);
  assert.equal(all.history.length, 30);
  assert.equal(all.paper.length, 10);
  assert.equal(all.open.length, 1);
  report.series[0].start++;
  assert.equal(dataset(report, live).history.length, 0);
  assert.equal(dataset(undefined, live).paper.length, 10);
});
test('paper results use committed capital and entry labels never come from post-entry prices', () => {
  const { report, live, closed } = testCase();
  delete closed[0].condition;
  report.series[0].labels[start] = 'Falling';
  const latest = dataset(report, live).paper.at(-1);
  assert.equal(latest.condition, 'Falling');
  assert.ok(latest.inferred);
  assert.equal(latest.net, 0.01);
  assert.ok(latest.gross > latest.pnl);
  assert.equal(metrics([]).avg, null);
  const m = metrics([
    { net: 0.04, entryTime: start },
    { net: -0.02, entryTime: start + 86400 },
  ]);
  assert.equal(m.win, 0.5);
  assert.equal(m.factor, 2);
  assert.equal(m.avg, 0.01);
});
