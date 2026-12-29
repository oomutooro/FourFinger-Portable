'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const ctx = { window: {} };
vm.runInNewContext(fs.readFileSync(path.join(__dirname, '../trial/technicals.js'), 'utf8'), ctx);
const { analyze } = ctx.window.technicals;
const make = (fn) =>
  Array.from({ length: 120 }, (_, i) => {
    const c = fn(i);
    return [i * 300, c, c + 1, c - 1, c];
  });
test('EMA 5/8 identifies completed transitions without the forming bar', () => {
  const { emaPair } = ctx.window.technicals;
  const candles = make((i) => (i < 118 ? 100 : i === 118 ? 109 : 70));
  const closed = emaPair(candles, true);
  assert.equal(closed.five.at(-1), 103);
  assert.equal(closed.eight.at(-1), 102);
  assert.equal(closed.direction, 1);
  assert.equal(closed.last.at, 118 * 300);
  assert.equal(closed.last.age, 0);
  assert.equal(closed.last.up, true);
  assert.equal(emaPair(candles).last.up, false);
  assert.equal(emaPair(candles.slice(0, 9), true), null);
  assert.equal(emaPair(make(() => 100)).last, undefined);
  candles[5][4] = NaN;
  assert.equal(emaPair(candles), null);
});
test('four EMA order uses worker warmup and excludes the forming close', () => {
  const bars = make((i) => 300 - i);
  const pair = ctx.window.technicals.emaPair(bars);
  assert.equal(pair.bias, -1);
  assert.ok(
    pair.five.at(-1) < pair.eight.at(-1) &&
      pair.eight.at(-1) < pair.twenty.at(-1) &&
      pair.twenty.at(-1) < pair.fifty.at(-1),
  );
  const seeded = bars.map((row) => [...row, 250, 230]);
  seeded.at(-1)[4] = 10000;
  const warm = ctx.window.technicals.emaPair(seeded, true);
  assert.equal(warm.twenty.at(-1), 230);
  assert.equal(warm.fifty.at(-1), 250);
  assert.equal(warm.bias, -1);
});
test('Wilder RSI, ADX, SMA and MACD agree on steady moves', () => {
  const up = analyze(make((i) => i + 101));
  assert.equal(up.rsi, 100);
  assert.equal(up.adx, 100);
  assert.equal(up.fast.at(-1), 210.5);
  assert.equal(up.slow.at(-1), 195.5);
  assert.equal(up.atr, 2);
  assert.ok(Math.abs(up.macd - 7) < 0.01);
  assert.equal(up.bias, 'Bullish');
  const down = analyze(make((i) => 300 - i));
  assert.equal(down.rsi, 0);
  assert.equal(down.bias, 'Bearish');
});
test('flat, short and corrupt series do not invent a trend', () => {
  const flat = make(() => 100);
  const t = analyze(flat);
  assert.equal(t.rsi, 50);
  assert.equal(t.adx, 0);
  assert.equal(t.percentB, null);
  assert.equal(t.bias, 'Mixed');
  assert.equal(analyze(flat.slice(-49)), null);
  flat[1][1] = NaN;
  assert.equal(analyze(flat), null);
  flat[1] = null;
  assert.equal(analyze(flat), null);
});
test('levels are confirmed pivots on the correct side of the close', () => {
  const bars = make((i) => 100 + 5 * Math.sin((i * Math.PI) / 8));
  const first = analyze(bars);
  assert.ok(first.levels.resistance[0].value > first.close);
  assert.ok(first.levels.support[0].value < first.close);
  assert.ok(first.levels.support[0].touches > 1);
  bars.at(-1)[2] = 500;
  assert.ok(analyze(bars).levels.highs.every((v) => v < 500));
});
