'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const window = {};
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../trial/scorecard.js'), 'utf8'), {
  window,
});
const { audit, match, health, verdict } = window.scorecard;
const start = Date.parse('2026-12-29T13:00:00Z') / 1000;
test('crypto reconciliation handles both directions and separates modeled costs', () => {
  const rows = [1, -1].map((side) => {
    const entry = 100 * (1 + side * 0.0005),
      exit = (100 + side) * (1 - side * 0.0005);
    return {
      side,
      entry,
      exit,
      frame: 'M1',
      entry_time: start,
      qty: 1,
      pnl: (exit - entry) * side - (exit + entry) * 0.001,
    };
  });
  const v = audit(rows);
  assert.ok(Math.abs(v.gross - 2) < 1e-9);
  // Both entry and exit fees are assessed on the slipped prices.
  assert.ok(Math.abs(v.fees - (100.05 + 100.9495 + 99.95 + 99.0495) * 0.001) < 1e-9);
  assert.ok(Math.abs(v.slippage - 0.2) < 1e-9);
  assert.equal(v.mismatches, 0);
  rows[1].pnl += 0.1;
  rows[1].entry_time += 46;
  assert.equal(audit(rows).mismatches, 1);
  assert.equal(audit(rows).late, 1);
});
test('matches require the same second, direction, study and agent and are one-to-one', () => {
  const p = { symbol: 'XAUUSD', frame: 'M5', agent: 'MACD', side: 1 };
  const f = { ...p, opened: start, rule: 'current' };
  const pairs = match(
    [{ ...p, entry_time: start }],
    [
      { ...f, opened: start + 1 },
      { ...f, agent: 'Pullback' },
      { ...f, side: -1 },
      { ...f, rule: 'trail' },
      f,
      f,
    ],
  );
  assert.equal(pairs.length, 1);
  assert.equal(pairs[0][1], f);
});
test('review waits for past Kampala dates, ignores old entries and needs a control for promotion', () => {
  const fills = (pnl) =>
    Array.from({ length: 30 }, (_, i) => {
      const opened = start + 86400 * (i % 3) + i;
      return { opened, closed: opened + 60, pnl };
    });
  const now = start + 3 * 86400;
  const a = fills(1),
    b = fills(0.5);
  assert.equal(verdict(a, b, now - 86400).action, 'Observe');
  assert.equal(verdict(a, b, now).action, 'Review promotion');
  assert.equal(verdict(a, [], now).action, 'Observe');
  assert.equal(verdict(a, a, now).action, 'Observe');
  assert.equal(verdict(fills(-1), b, now).action, 'Review retirement');
  a[0].opened = start - 1;
  a[1].closed = now + 1;
  assert.equal(verdict(a, b, now).n, 28);
});
test('health warns on stale and missing feeds, preserving finished snapshots', () => {
  assert.equal(health({ at: start, end: start + 900 }, null, start + 151).length, 2);
  assert.equal(health({ done: true }, { done: true }, start).length, 0);
});
