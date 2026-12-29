'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const { replayRisk, riskSummary } = require('../trial/quant');
const fill = (opened, closed, pnl, side = 1) => ({
  symbol: 'XAUUSD',
  frame: 'M5',
  rule: 'cross',
  opened,
  closed,
  pnl,
  side,
});
const group = (symbol) => (symbol === 'EURUSD' ? 'Forex' : 'Metals');
test('sizing ignores simultaneous, overlapping and future exits and separates buckets', () => {
  const rows = Array.from({ length: 20 }, () => fill(1, 10, -1));
  rows.push(
    fill(10, 12, 100),
    fill(11, 15, 1),
    fill(11, 16, -1, -1),
    { ...fill(11, 14, 1), symbol: 'EURUSD' },
    { ...fill(11, 14, 1), rule: 'stack' },
    fill(13, 18, 1),
    fill(15, 30, 1),
  );
  const result = replayRisk(rows.reverse(), group, 20);
  assert.equal(result.length, 26);
  assert.deepEqual(
    result.filter((p) => p.size < 1).map((p) => p.closed),
    [15],
  );
  assert.equal(result.find((p) => p.closed === 18).ready, true);
  assert.equal(rows[0].size, undefined);
});
test('drawdown batches simultaneous fills and includes the initial loss', () => {
  const rows = [fill(1, 2, -4), fill(1, 2, 3), fill(2, 3, 2), fill(3, 4, -3)].map((p, i) => ({
    ...p,
    size: i === 3 ? 0.5 : 1,
  }));
  const r = riskSummary(rows);
  assert.deepEqual(r.base, { net: -2, drawdown: 3, tail: null });
  assert.equal(r.shadow.drawdown, 1.5);
  assert.equal(r.flat.net, -1.75);
  assert.equal(riskSummary([]), null);
  assert.equal(riskSummary(Array(5).fill(rows).flat()).base.tail, -4);
});
test('saved fills require matching trial and respect selection after sizing', () => {
  const window = { quant: { replayRisk, riskSummary } };
  require('node:vm').runInNewContext(
    require('node:fs').readFileSync(
      require('node:path').join(__dirname, '../trial/forward.js'),
      'utf8',
    ),
    { window },
  );
  const api = {
    row: (...cells) => cells.join('|'),
    table: (_, rows) => rows.join(' '),
    stamp: String,
    pnl: String,
  };
  const run = { trial: 1, end: 100, at: 30 };
  const riskTape = Array.from({ length: 20 }, () => ({ ...fill(1, 5, -1), frame: 'M15' }));
  riskTape.push(fill(6, 8, 2));
  window.riskSnapshot = { markets: { ...run, riskTape } };
  const draw = () =>
    window.forwardUI.riskPanel(
      api,
      [{ ...fill(1, 2, 1), crypto: false }],
      {},
      {
        parallel: run,
        assets: { XAUUSD: { group: 'Metals' } },
      },
    );
  assert.match(draw(), /EMA 5 \/ 8\|1\|1\|1\|2\|1\|1/);
  run.trial++;
  assert.match(draw(), /Waiting for markets/);
});
