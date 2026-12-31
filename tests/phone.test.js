'use strict';
const { test } = require('node:test');
const assert = require('node:assert/strict');
const { valid, status, newer, plot } = require('../docs/monitor.js');

function fixture() {
  const stats = { closed: 0, wins: 0, net: 0 };
  const account = {
    ...stats, equity: 10000, buys: 0, sells: 0, halted: false, paused: false, curve: [0],
  };
  const feed = { at: 1000, done: false, fresh: 5, total: 50 };
  return {
    version: 1,
    end: 3000,
    markets: {
      ...feed, checks: 4, book: account,
      gold: { ...stats, long: stats, short: stats, signals: 0, blocks: 0, open: false },
    },
    crypto: {
      ...feed,
      books: Object.fromEntries(['M1', 'M5', 'M15', 'M30', 'H1'].map(f => [f, account])),
    },
  };
}

test('monitor refuses partial data, missing accounts and inconsistent net history', () => {
  assert.equal(valid(null), false);
  const data = fixture();
  assert.equal(valid(data), true);
  data.markets.book.net = 25;
  assert.equal(valid(data), false);
  data.markets.book.net = 0;
  delete data.crypto.books.M1;
  assert.equal(valid(data), false);
});

test('either stale scanner affects the status and both must finish', () => {
  const data = fixture();
  assert.equal(status(data, 1020, false), 'Updates current');
  assert.equal(status(data, 1020, true), 'Saved report');
  data.markets.at = 1920;
  assert.equal(status(data, 1920, false), 'Updates delayed');
  data.crypto.done = true;
  assert.equal(status(data, 3100, false), 'Final update pending');
  data.markets.done = true;
  assert.equal(status(data, 3100, true), 'Trial complete');
});

test('a stale public response cannot overwrite either newer scanner or a final snapshot', () => {
  const saved = fixture();
  const next = fixture();
  next.crypto.at++;
  assert.equal(newer(next, saved), true);
  next.markets.at--;
  assert.equal(newer(next, saved), false);
  next.markets.at++;
  saved.markets.done = true;
  assert.equal(newer(next, saved), false);
});

test('empty, flat and mixed equity paths have finite coordinates', () => {
  for (const sample of [[0], [0, 0], [0, 1, -1], [0, -5, -2]]) {
    const line = plot(sample);
    assert.ok(Number.isFinite(line.zero) && Number.isFinite(line.last));
    assert.doesNotMatch(line.path, /NaN|Infinity/);
    assert.match(line.path, /L315/);
  }
});
