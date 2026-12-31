/* Run with node --test tests/dashboard.test.js. Uses no local account data. */
'use strict';
const test = require('node:test');
const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const source = fs.readFileSync(path.join(__dirname, '../trial/dashboard.js'), 'utf8');
const world = fs.readFileSync(path.join(__dirname, '../trial/market_dashboard.js'), 'utf8');
const html = fs.readFileSync(path.join(__dirname, '../trial/Dashboard.html'), 'utf8');
const insights = [
  'technicals',
  'analysis',
  'flow',
  'strategy_stats',
  'forward',
  'experiments',
  'intelligence',
  'scorecard',
].map((name) => fs.readFileSync(path.join(__dirname, '../trial/' + name + '.js'), 'utf8'));
const at = 1800000006;

test('zone bands use the latest twenty completed candles and simple ATR', () => {
  const window = {};
  vm.runInNewContext(insights[0], { window });
  const rows = Array.from({ length: 20 }, (_, i) => [i, 100, 101, 99, 100]);
  assert.equal(window.technicals.zones(rows.slice(1)), null);
  const [buy, sell] = window.technicals.zones([[0, 100, 500, 50, 100], ...rows]);
  assert.equal(buy.low, 99);
  assert.equal(buy.high, 99.7);
  assert.equal(buy.stop, 98);
  assert.equal(sell.low, 100.3);
  assert.equal(sell.high, 101);
  assert.equal(sell.stop, 102);
});

test('strategy review separates rejected calls and matched exit timing', () => {
  const window = {};
  vm.runInNewContext(insights[4], { window });
  const api = { esc: String, row: (...cells) => cells.join(' '), table: (_, rows) => rows.join(' '),
    stamp: String, pnl: String, now: () => at };
  const catalog = [{ group: 'Crypto', symbol: 'ETH', frame: 'M5' }];
  const call = { symbol: 'ETH', frame: 'M5', side: -1, agent: 'trend', net: 0.15,
    one: -0.1, lateNet: 0.2, selected: 'BTC disagrees', noBTC: '', baseline: 'BTC disagrees' };
  const learning = { at, trial: 1, latest: {}, pending: [], closed: [], open: {},
    resolved: [call, { ...call, symbol: 'SOL', net: 55 }] };
  const paired = [{ lab: { scores: { sameEntry: { n: 1, net: 0.1 }, pairedExit: { n: 1, net: 0.3 } } } }];
  const panel = window.forwardUI.learningPanel(api, catalog, { at, start: 1, learning }, null, paired);
  assert.match(panel, /BTC disagrees/);
  assert.match(panel, /Protected without BTC 1 1 -0.1 0.15 0.2/);
  assert.match(panel, /One bar 0.1 · Selected exit 0.3/);
  assert.doesNotMatch(panel, /SOL/);
});

test('entry quality keeps the main ranking separate from forecast windows', () => {
  const window = {};
  vm.runInNewContext(insights[4], { window });
  const api = { esc: String, row: (...cells) => cells.join(' '), table: (_, rows) => rows.join(' '), stamp: String, pnl: String };
  const catalog = [{ symbol: 'XAUUSD', frame: 'M5', group: 'Metals' }];
  const markets = { parallel: { reportDay: '2026-12-29', ranks: [
    { symbol: 'XAUUSD', frame: 'M5', name: 'MACD', n: 4, net: 2, bp: 50 },
    { symbol: 'EURUSD', frame: 'M5', name: 'Squeeze' },
  ] } };
  const lab = { pending: [], scores: { dynamic: { n: 3, wins: 1, net: 0.12 }, accepted: { n: 2 } },
    last: { moves: { 3: 25 }, cost: 8, side: 1, horizon: 3, reason: 'Level in path' } };
  const panel = window.forwardUI.entryLab(api, [{ ...catalog[0], lab }], catalog, null, markets);
  assert.match(panel, /Level in path/);
  assert.match(panel, /Selected exit 3 2 1 0.12 4.00/);
  assert.match(panel, /MACD/);
  assert.doesNotMatch(panel, /Squeeze/);
  assert.match(panel, /2026-12-29-Markets.md/);
});

test('timeframe panel separates scores, missing candles and inactive strategies', () => {
  const window = {};
  vm.runInNewContext(insights[4], { window });
  const api = { esc: String, row: (...cells) => cells.join(' '), table: (_, rows) => rows.join(' '), stamp: String, pnl: String };
  const panel = window.forwardUI.teamReview(api, [{
    symbol: 'XAUUSD', frame: 'M5',
    review: { scores: { lower: { n: 4, hits: 3 } }, last: {
      votes: { MACD: 0 }, status: {}, predictions: { lower: 0 }, parts: [], lower: 'M1', end: at,
    } },
  }]);
  assert.match(panel, /75.0%/);
  assert.match(panel, /M1 missing/);
  assert.match(panel, /MACD/);
  assert.match(panel, /No selection/);
});

function fixture() {
  const candles = Array.from({ length: 64 }, (_, i) => [at - 6 - (63 - i) * 60, 101, 103, 99, 102, 100]);
  const pair = {
    mark: 102,
    candles,
    buy: [false, false, false],
    sell: [false, false, false],
    evaluated: true,
    bullish: true,
    slow: 99,
    priorTrend: true,
    priorRsi: 32,
    rsi: 40,
    priorLower: 99,
    rising: true,
    high: 105,
    volume: 120,
    average: 100,
  };
  const books = {},
    markets = {};
  for (const f of ['M1', 'M5', 'M15', 'M30', 'H1']) {
    books[f] = {
      signals: [],
      nav: 10000,
      base: 10000,
      peak: 10000,
      pos: {},
      closed: [],
      seen: { BTC: 1, ETH: 1 },
      curve: [[at, 10000]],
    };
    markets[f] = { BTC: structuredClone(pair), ETH: structuredClone(pair) };
  }
  return {
    at,
    start: at - 600,
    end: at + 30000,
    feeds: 50,
    books,
    monitor: { markets, coins: ['BTC', 'ETH'] },
  };
}

// Stand in for the static page and the snapshot loader during offline tests.
function dashboard(data, markets, backtestData, experimentData) {
  const nodes = {},
    listeners = {};
  for (const [, id] of html.matchAll(/id="([^"]+)"/g)) {
    nodes[id] = {
      id,
      clientWidth: 700,
      clientHeight: 275,
      scrollTop: 0,
      options: [],
      value: 'all',
      addEventListener: (type, fn) => (listeners[id + type] = fn),
      classList: { add() {}, remove() {}, toggle() {} },
      setAttribute(k, v) {
        this[k] = v;
      },
      getAttribute(k) {
        return this[k] ?? 'true';
      },
      querySelector() {
        return null;
      },
      insertAdjacentHTML(_, s) {
        this.innerHTML = s + this.innerHTML;
      },
      replaceChildren(...options) {
        this.options = options;
      },
      getBoundingClientRect() {
        return { top: 100, bottom: 500 };
      },
    };
  }
  const context = {
    document: {
      getElementById: (id) => nodes[id],
      querySelectorAll: () => [],
      addEventListener: (type, fn) => (listeners[type] = fn),
      createElement: () => ({ remove() {} }),
      head: {
        appendChild(script) {
          if (script.src.startsWith('markets.js')) context.window.markets = markets;
          else context.window.trial = data;
          script.onload();
        },
      },
    },
    window: { innerHeight: 900, backtestData, experimentData },
    Date: class extends Date {
      static now() {
        return at * 1000;
      }
    },
    Option: class {
      constructor(label, v) {
        this.value = v;
      }
    },
    ResizeObserver: class {
      observe() {}
    },
    setInterval(fn, ms) {
      listeners[ms] = fn;
      return ms;
    },
    clearInterval(ms) {
      delete listeners[ms];
    },
  };
  vm.createContext(context);
  if (markets) {
    insights.forEach((code) => vm.runInContext(code, context));
    vm.runInContext(world, context);
  }
  vm.runInContext(source, context);
  return {
    nodes,
    click: (dataset) => listeners.click({ target: { closest: () => ({ dataset }) } }),
    market: (dataset) => listeners.worldclick({ target: { closest: () => ({ dataset }) } }),
    choose: (id, dataset) => listeners[id + 'click']({ target: { closest: () => ({ dataset }) } }),
    playStep: () => listeners[2000](),
    update(newData) {
      data = newData;
      nodes.refresh.onclick();
    },
  };
}

test('chart cost previews include both directions and the net veto', () => {
  const crypto = fixture();
  const check = {
    passed: true,
    room: 85,
    breakEven: 32,
    minimum: 64,
    plan: {
      passed: false,
      reason: 'Net reward below stop risk',
      multiple: 3,
      gross: 1,
      cost: 0.32,
      net: 0.68,
      risk: 1,
      ratio: 0.68,
      objective: 101,
      limit: 'resistance',
    },
  };
  crypto.monitor.markets.M1.BTC.costCheck = check;
  crypto.monitor.markets.M1.BTC.shortCost = {
    ...check,
    plan: { ...check.plan, passed: true, net: 1.12, ratio: 1.12 },
  };
  const html = dashboard(crypto).nodes['crypto-cost'].innerHTML;
  assert.match(html, /Net reward below stop risk/);
  assert.match(html, /Short · Passes cost check/);
  assert.match(html, /Net reward\/risk 1\.12/);
});

test('the freeze remains visible while strategy inspection and filter resets work', () => {
  const crypto = fixture();
  crypto.frozen = ['M1'];
  crypto.monitor.markets.M1.BTC.costCheck = {
    passed: false,
    room: 12,
    breakEven: 32,
    minimum: 64,
    fee: 10,
    slip: 5,
    spread: 2,
    estimated: true,
    multiple: 2,
    drift: 1,
  };
  crypto.books.M1.closed.push({
    cost_screen: 'room-v1',
    symbol: 'BTC',
    agent: 'trend',
    condition: 'Range',
    entry_time: at - 90,
    exit_time: at - 60,
    entry: 100.05,
    exit: 99.95,
    qty: 1,
    cost: 100.15005,
    pnl: -0.3,
    exit_reason: 'Stop',
  });
  const paper = {
    book: {
      at,
      start: at - 100,
      end: at + 500,
      nav: 10000,
      pos: {},
      closed: [],
      events: [],
      counts: {},
      checks: 0,
    },
    assets: { XAUUSD: { group: 'Metals', status: 'Closed', bars: {}, errors: {} } },
    frames: { M5: 5 },
    rules: {},
    newChecks: 0,
  };
  const report = {
    version: 1,
    screen: 'room-v1',
    series: [
      {
        symbol: 'XAUUSD',
        frame: 'M5',
        group: 'Metals',
        start: at - 100,
        first: at - 1200,
        until: at - 300,
        bars: 160,
        tested: 40,
        unfinished: [],
        labels: {},
        trades: [['MACD', 'Range', at - 900, at - 600, 0.002, 'Target', 100, 100.2]],
      },
    ],
  };
  const comparisons = {
    version: 1,
    screen: report.screen,
    series: [
      {
        ...report.series[0],
        from: at - 2000,
        split: at - 1000,
        tests: Object.fromEntries(
          [
            'current',
            'alignment',
            'trend',
            'regime',
            'trail',
            'target',
            'cross',
            'confirmed',
            'crossTrail',
          ].map((id) => [
            id,
            [[], [[id === 'cross' ? 'EMA 5/8' : 'MACD', 'Range', at - 900, at - 600, 0.002, 'Target']]],
          ]),
        ),
      },
    ],
  };
  const ui = dashboard(crypto, paper, report, comparisons),
    n = ui.nodes;
  ui.click({ view: 'scorecard' });
  assert.equal(n.scorecard.hidden, false);
  assert.match(n.scorecard.innerHTML, /Strategy performance centre/);
  assert.match(n.scorecard.innerHTML, /Waiting for a matching study checkpoint/);
  ui.click({ view: 'intelligence' });
  assert.equal(n.scorecard.hidden, true);
  assert.equal(n['lab-symbol'].value, 'XAUUSD');
  assert.match(n['exp-output'].innerHTML, /EMA 5\/8 cross/);
  assert.match(n['exp-output'].innerHTML, /\+0.200%/);
  assert.match(n['exp-detail'].innerHTML, /Small later sample/);
  ui.choose('exp-output', { rule: 'trail' });
  assert.match(n['exp-detail'].innerHTML, /highest completed bid high/);
  n['exp-watch'].onclick();
  assert.match(n['exp-output'].innerHTML, /Closed/);
  n['exp-rules'].onclick();
  assert.match(n['lab-ranking'].innerHTML, /\+0.20%/);
  assert.match(n['lab-evidence'].innerHTML, /Insufficient evidence/);
  ui.choose('lab-matrix', { agent: 'MACD', axis: 'frame', value: 'M5' });
  assert.equal(n['lab-agent'].value, 'MACD');
  assert.doesNotMatch(n['exp-output'].innerHTML, /EMA 5\/8 cross/);
  assert.match(n['exp-detail'].innerHTML, /All strategies/);
  assert.equal(n['lab-agent'].options.length, 6);
  assert.ok(Array.from(n['lab-agent'].options).some(o=>o.value==='Gold EMA 5/8'));
  n['lab-group'].onchange({ target: { value: 'Crypto' } });
  assert.equal(n['lab-symbol'].value, '');
  assert.equal(n['lab-agent'].value, '');
  assert.equal(n['lab-agent'].options.length, 4);
  n['lab-m1'].onclick();
  assert.equal(n['lab-frame'].value, 'M1');
  assert.match(n['exp-output'].innerHTML, /M1 entries are frozen/);
  n['exp-watch'].onclick();
  assert.match(n['exp-output'].innerHTML, /Frozen/);
  assert.match(n['exp-output'].innerHTML, /Blocked/);
  n['exp-rules'].onclick();
  assert.match(n['lab-coverage'].textContent, /M1 entries frozen/);
  assert.equal(n['lab-costs'].hidden, false);
  assert.match(n['lab-costs'].innerHTML, /-\$0\.30/);
  assert.match(n['lab-evidence'].innerHTML, /Entries frozen/);
  n['lab-reset'].onclick();
  assert.equal(n['lab-symbol'].value, '');
  assert.equal(n['lab-group'].value, '');
  assert.equal(n['lab-frame'].value, '');
  assert.equal(n['lab-costs'].hidden, true);
  ui.click({ view: 'monitor' });
  assert.match(n.frames.innerHTML, /Frozen/);
  assert.match(n.gates.innerHTML, /Entries frozen/);
  assert.match(n['crypto-cost'].innerHTML, /Entries frozen/);
  assert.match(n['crypto-cost'].innerHTML, /32.00 bp/);
  assert.match(n['crypto-cost'].innerHTML, /Assumed/);
  assert.match(n.strategies.innerHTML, /Frozen/);
  ui.click({ frame: 'M5' });
  assert.doesNotMatch(n.gates.innerHTML, /Entries frozen/);
  assert.equal(n['crypto-cost'].hidden, true);
  const mismatch = dashboard(crypto, paper, report, { ...comparisons, screen: 'old' });
  mismatch.click({ view: 'intelligence' });
  assert.match(mismatch.nodes['exp-output'].innerHTML, /unavailable/);
  const invalid = structuredClone(comparisons);
  invalid.series[0].tests.current[1][0][2] = at - 1001;
  const overlap = dashboard(crypto, paper, report, invalid);
  overlap.click({ view: 'intelligence' });
  assert.match(overlap.nodes['exp-output'].innerHTML, /unavailable/);
});

test('analysis uses closed candles, supports toggles, and replays real scan records', () => {
  const original = fixture();
  const candles = Array.from({ length: 120 }, (_, i) => {
    const c = 100 + Math.sin((i * Math.PI) / 6) * 3;
    return [at - 6 - 300 * (120 - i), c, c + 1, c - 1, c, 100];
  });
  const bar = {
    end: at - 6,
    close: candles.at(-1)[4],
    candles,
    checks: { Pullback: [true, false, true] },
  };
  const q = {
    group: 'Metals',
    status: 'Fresh',
    mark: 102,
    ts: at,
    bid: 101.9,
    ask: 102.1,
    bars: { M5: bar },
    errors: {},
  };
  const scan = {
    at,
    held: 0,
    exposure: 0,
    nav: 10000,
    gate: 'Active',
    checks: 0,
    fresh: 1,
    total: 1,
    available: 1,
    counts: { Pullback: 0 },
    opened: 0,
    blocked: 0,
    exits: 0,
  };
  const event = {
    at: at - 60,
    kind: 'skip',
    s: 'XAUUSD',
    f: 'M5',
    agent: 'Pullback',
    reason: 'Late scan',
  };
  const data = {
    book: {
      at,
      start: at - 3600,
      end: at + 600,
      nav: 10000,
      pos: {},
      closed: [],
      events: [event],
      counts: { Pullback: 1 },
      checks: 1,
      scans: [{ ...scan, at: at - 60, checks: 1, counts: { Pullback: 1 }, blocked: 1 }, scan],
    },
    assets: { XAUUSD: q },
    context: {
      charts: { XAUUSD: { H4: bar } },
      news: {
        Gold: {
          at,
          items: [
            {
              at,
              title: 'Headline <b>test</b>',
              source: 'Paper',
              url: 'https://news.google.com/rss/articles/example',
            },
            { at, title: 'not a valid link', url: 'javascript:alert(1)' },
          ],
        },
      },
    },
    rules: { Pullback: ['one', 'two', 'three'] },
    frames: { M5: 5 },
    newChecks: 0,
  };
  const before = JSON.stringify(data);
  const ui = dashboard(original, data),
    n = ui.nodes;
  ui.click({ view: 'analysis' });
  assert.match(n['study-chart'].innerHTML, /XAUUSD M5/);
  assert.doesNotMatch(n['study-chart'].innerHTML, /NaN/);
  assert.match(n.headlines.innerHTML, /&lt;b&gt;/);
  assert.doesNotMatch(n.headlines.innerHTML, /javascript:/);
  assert.match(n.levels.innerHTML, /S1/);
  n['show-levels'].onclick();
  assert.equal(n.levels.hidden, true);
  ui.choose('timeframes', { period: 'H4' });
  assert.match(n['study-update'].textContent, /Analysis only/);
  ui.choose('timeframes', { period: 'D1' });
  assert.match(n['study-chart'].innerHTML, /Waiting/);
  assert.equal(n['show-fast'].textContent, 'SMA 20');
  assert.equal(n['show-slow'].textContent, 'SMA 50');
  ui.click({ view: 'flow' });
  n['log-mode'].value = 'one';
  n['prior-scan'].onclick();
  assert.match(n['flow-events'].innerHTML, /Late scan/);
  ui.choose('network-map', { stage: 'risk' });
  assert.match(n['stage-detail'].innerHTML, /Blocked/);
  n['play-scans'].onclick();
  ui.playStep();
  assert.match(n['flow-time'].textContent, /Latest/);
  assert.match(n['flow-events'].innerHTML, /No entries/);
  assert.equal(JSON.stringify(data), before);
});

test('new decisions move the chart and manual selections pause following', () => {
  const data = fixture(),
    ui = dashboard(data);
  assert.equal(ui.nodes.pair.value, 'BTC');
  const next = structuredClone(data);
  next.at++;
  next.books.M5.signals.push([next.at, 'ETH', 'trend', 'BTC filter']);
  ui.update(next);
  assert.match(ui.nodes.chart.innerHTML, /ETH M5/);
  assert.match(ui.nodes.feed.innerHTML, /Blocked ETH/);
  assert.match(ui.nodes.strategies.innerHTML, /BTC filter/);
  ui.click({ frame: 'M1', pair: 'BTC' });
  const later = structuredClone(next);
  later.at++;
  later.books.H1.signals.push([later.at, 'ETH', 'bounce', 'Cap']);
  ui.update(later);
  assert.match(ui.nodes.chart.innerHTML, /BTC M1/);
  ui.nodes.follow.onclick();
  assert.match(ui.nodes.chart.innerHTML, /ETH H1/);
  ui.click({ filter: 'trades' });
  assert.doesNotMatch(ui.nodes.feed.innerHTML, /Blocked ETH/);
  ui.click({ view: 'performance' });
  assert.match(ui.nodes.performance.innerHTML, /Signal decisions/);
  assert.doesNotMatch(ui.nodes.performance.innerHTML, /NaN/);
});

test('gold is the initial chart, stock CFD and FX data are separated from crypto', () => {
  const original = fixture(),
    sample = original.monitor.markets.M1.BTC;
  const candles = sample.candles.map((row, i) => [at - 6 - 300 * (64 - i), ...row.slice(1)]);
  const bar = { end: at - 6, close: 102, candles, checks: { Pullback: [true, false, true] } };
  const q = {
    group: 'Metals',
    status: 'Fresh',
    mark: 102,
    ts: at,
    bid: 101.9,
    ask: 102.1,
    bars: { M5: bar },
    errors: {},
  };
  const data = {
    book: {
      at,
      start: at - 3600,
      end: at + 600,
      nav: 10000,
      pos: {},
      closed: [],
      events: [],
      counts: { Pullback: 2 },
      checks: 2,
    },
    assets: {
      XAUUSD: q,
      EURUSD: { ...q, group: 'Forex' },
      AAPL: { ...q, status: 'Closed', group: 'Stock CFDs', bars: {} },
    },
    rules: { Pullback: ['one', 'two', 'three'] },
    frames: { M5: 5 },
    newChecks: 2,
  };
  const ui = dashboard(original, data);
  assert.match(ui.nodes['world-chart'].innerHTML, /XAUUSD M5/);
  assert.match(ui.nodes['world-chart-ema'].innerHTML, /EMA 5/);
  assert.match(ui.nodes['world-chart'].innerHTML, /var\(--ema-five\)/);
  ui.nodes['world-chart-ema'].onclick();
  assert.doesNotMatch(ui.nodes['world-chart'].innerHTML, /var\(--ema-five\)/);
  assert.match(ui.nodes['world-chart-ema'].innerHTML, /Show lines/);
  assert.match(ui.nodes['world-strategies'].innerHTML, /2\/3/);
  assert.match(ui.nodes.overview.innerHTML, /2 \/ 3/);
  assert.match(ui.nodes.overview.innerHTML, /67% fresh/);
  assert.doesNotMatch(ui.nodes.overview.innerHTML, /NaN|Infinity|<polyline/);
  assert.match(ui.nodes.decisions.innerHTML, /One condition remaining/);
  ui.market({ group: 'Stock CFDs' });
  assert.match(ui.nodes.universe.innerHTML, /AAPL/);
  assert.doesNotMatch(ui.nodes.universe.innerHTML, /XAUUSD/);
  ui.market({ instrument: 'AAPL', interval: 'M5' });
  assert.match(ui.nodes['world-chart'].innerHTML, /Closed/);
  assert.equal(ui.nodes['world-chart-ema'].hidden, true);
  ui.market({ instrument: 'EURUSD', interval: 'M5' });
  assert.match(ui.nodes['world-chart'].innerHTML, /EURUSD M5/);
  data.book.events.push({
    s: 'XAUUSD',
    f: 'M5',
    agent: 'Pullback',
    kind: 'skip',
    at,
    reason: 'Late scan',
  });
  ui.nodes['follow-markets'].onclick();
  assert.match(ui.nodes['world-chart'].innerHTML, /XAUUSD M5/);
  assert.match(ui.nodes.decisions.innerHTML, /Late scan/);
  ui.market({ instrument: 'EURUSD', interval: 'M5' });
  assert.equal(ui.nodes['follow-markets']['aria-checked'], 'false');
  ui.click({ view: 'monitor' });
  assert.match(ui.nodes.chart.innerHTML, /BTC M1/);
  ui.click({ view: 'world' });
  assert.match(ui.nodes['world-chart'].innerHTML, /EURUSD M5/);
  assert.doesNotMatch(ui.nodes.scoreboard.innerHTML, /NaN/);
  ui.click({ view: 'intelligence' });
  ui.nodes['exp-watch'].onclick();
  assert.match(ui.nodes['exp-output'].innerHTML, /data-watch-market="XAUUSD"/);
  ui.click({ watchMarket: 'XAUUSD', interval: 'M5' });
  assert.equal(ui.nodes.world.hidden, false);
  assert.match(ui.nodes['world-chart'].innerHTML, /XAUUSD M5/);
  ui.click({ view: 'intelligence' });
  ui.nodes['lab-reset'].onclick();
  assert.match(ui.nodes['exp-output'].innerHTML, /data-pair="BTC" data-frame="M5"/);
  assert.doesNotMatch(ui.nodes['exp-output'].innerHTML, /data-frame="M1"/);
  ui.click({ pair: 'BTC', frame: 'M5' });
  assert.match(ui.nodes.chart.innerHTML, /BTC M5/);
});

test('market cards, activity filters, chart focus and marker visibility use the recorded data', () => {
  const original = fixture();
  const candles = original.monitor.markets.M1.BTC.candles.map((r,i) =>
    [at - 6 - 300 * (64 - i), ...r.slice(1)]);
  const bar = { end: at - 6, close: 102, candles, checks: { Pullback: [false, false, false] } };
  const data = {
    book: {
      at, start: at - 3600, end: at + 600, nav: 10001, pos: {}, closed: [],
      counts: { Pullback: 2 }, checks: 2,
      scans: [{ nav: 10000, checks: 0 }, { nav: 10001, checks: 2 }],
      events: [
        { s: 'XAUUSD', f: 'M5', agent: 'Pullback', kind: 'buy', at: at - 550, reason: 'Entry accepted' },
        { s: 'XAUUSD', f: 'M5', agent: 'Pullback', kind: 'skip', at: at - 90, reason: 'Position held' },
      ],
    },
    assets: { XAUUSD: { group: 'Metals', status: 'Fresh', mark: 102, ts: at, bid: 101.9, ask: 102.1, bars: { M5: bar }, errors: {} } },
    rules: { Pullback: ['one', 'two', 'three'] }, frames: { M5: 5 }, newChecks: 2,
  };
  const serialized = JSON.stringify(data);
  const ui = dashboard(original, data), n = ui.nodes;
  assert.match(n.overview.innerHTML, /Equity over recent scans/);
  assert.match(n.overview.innerHTML, /New checks per recent scan/);
  assert.match(n.overview.innerHTML, /100% fresh/);
  assert.doesNotMatch(n.overview.innerHTML, /NaN|Infinity/);
  assert.match(n['world-chart'].innerHTML, />×<\/text>/);
  n['world-chart-blocks'].onclick();
  assert.doesNotMatch(n['world-chart'].innerHTML, />×<\/text>/);
  assert.match(n['world-chart'].innerHTML, />B<\/text>/);
  ui.market({ kind: 'trades' });
  assert.match(n.decisions.innerHTML, /Entry accepted/);
  assert.doesNotMatch(n.decisions.innerHTML, /Position held/);
  ui.market({ kind: 'skip' });
  assert.doesNotMatch(n.decisions.innerHTML, /Entry accepted/);
  assert.match(n.decisions.innerHTML, /Position held/);
  ui.market({ kind: 'all' });
  assert.match(n.decisions.innerHTML, /Entry accepted/);
  assert.doesNotMatch(n['world-chart'].innerHTML, />×<\/text>/);
  n['chart-focus']['aria-pressed'] = 'false';
  n['chart-focus'].onclick();
  assert.equal(n['chart-focus']['aria-label'], 'Restore chart');
  n['chart-focus'].onclick();
  assert.equal(n['chart-focus']['aria-label'], 'Expand chart');
  assert.equal(JSON.stringify(data), serialized);
});

test('parallel studies show both sides, price checks and independent records without stale or M1 fills', () => {
  const crypto = fixture();
  const candles = crypto.monitor.markets.M1.BTC.candles.map((r, i) => [
    at - 6 - 300 * (64 - i),
    ...r.slice(1),
  ]);
  const series = {
    symbol: 'XAUUSD',
    frame: 'M5',
    tick: at,
    end: at - 6,
    bars: 2,
    bias: -1,
    ema: [99, 100, 101, 102],
    decision: 'Waiting for prior low break',
    pos: {
      short: {
        symbol: 'XAUUSD',
        frame: 'M5',
        side: -1,
        rule: 'stack',
        opened: at - 300,
        entry: 103,
        stop: 105,
        target: 100,
        mark: 102,
        pnl: 0.85,
        marked: at,
      },
    },
    results: { stack: { n: 2, shorts: 1, wins: 1, net: 0.4, shortNet: 0.9, blocked: 1 } },
    events: [{ at, rule: 'stack', kind: 'skip', why: 'Costs: test', side: -1 }],
  };
  const data = {
    book: {
      at,
      start: at - 900,
      end: at + 500,
      nav: 10000,
      pos: {},
      closed: [],
      events: [],
      counts: { Pullback: 0 },
      checks: 0,
    },
    frames: { M5: 5 },
    rules: { Pullback: ['one', 'two', 'three'] },
    newChecks: 0,
    assets: {
      XAUUSD: {
        group: 'Metals',
        status: 'Fresh',
        ts: at,
        mark: 102,
        bid: 101.9,
        ask: 102.1,
        bars: { M5: { end: at - 6, close: 102, candles, checks: { Pullback: [false, false, true] } } },
        errors: {},
      },
    },
    parallel: {
      at,
      start: at - 600,
      end: at + 500,
      trial: at - 900,
      version: 1,
      series: { 'XAUUSD:M5': series },
    },
  };
  const ui = dashboard(crypto, data),
    n = ui.nodes;
  assert.equal(n['world-chart-parallel'].hidden, false);
  assert.match(n['world-chart-parallel'].innerHTML, /prior low 99/);
  n['world-chart-parallel'].onclick();
  assert.equal(n['lab-frame'].value, 'M5');
  assert.match(n['exp-output'].innerHTML, /\+0.900%/);
  assert.match(n['exp-output'].innerHTML, /-0.500%/);
  assert.match(n['exp-output'].innerHTML, /\+0.200%/);
  assert.match(n['exp-detail'].innerHTML, /Short/);
  assert.match(n['exp-detail'].innerHTML, /Costs: test/);
  assert.match(n['exp-detail'].innerHTML, /prior low 99/);
  assert.doesNotMatch(n['exp-detail'].innerHTML, /NaN|undefined/);
  n['lab-m1'].onclick();
  assert.match(n['exp-output'].innerHTML, /enabled in the main account/);
  assert.match(n['exp-output'].innerHTML, /Parallel tests use M5/);
  data.parallel.trial++;
  n['lab-gold'].onclick();
  assert.match(n['exp-output'].innerHTML, /matching checkpoint/);
  assert.equal(n['exp-detail'].innerHTML, '');
});

test('shorts use the ask to cover, display sell entries and include both crypto fees', () => {
  const d = fixture();
  const p = {
    symbol: 'BTC',
    agent: 'trend',
    side: -1,
    i: 0,
    entry_time: at - 65,
    entry: 100,
    mark: 98,
    qty: 1,
    cost: 100.1,
    stop: 105,
    reason: 'Down',
  };
  d.books.M1.pos.BTC = p;
  const ui = dashboard(d);
  assert.match(ui.nodes.positions.innerHTML, /\+\$1\.75/);
  assert.match(ui.nodes.chart.innerHTML, />S<\/text>/);
  assert.match(ui.nodes.feed.innerHTML, /Shorted BTC/);
  const later = structuredClone(d);
  later.at++;
  delete later.books.M1.pos.BTC;
  later.books.M1.closed.push({
    ...p,
    exit: 98,
    exit_reason: 'above EMA50',
    exit_time: later.at,
    pnl: 1.75,
  });
  ui.update(later);
  assert.match(ui.nodes.feed.innerHTML, /Covered BTC/);
  assert.match(ui.nodes.chart.innerHTML, />B<\/text>/);
});

test('open positions and exits show net P&L and chart markers', () => {
  const data = fixture();
  const p = {
    symbol: 'ETH',
    entry_time: at - 65,
    agent: 'trend',
    i: 0,
    entry: 100,
    mark: 102,
    qty: 1,
    cost: 100.1,
    stop: 98,
    reason: 'test',
  };
  data.books.M1.pos.ETH = p;
  const ui = dashboard(data);
  assert.match(ui.nodes.positions.innerHTML, /\+\$1\.75/);
  assert.match(ui.nodes.strategies.innerHTML, /Holding/);
  assert.match(ui.nodes.chart.innerHTML, />B<\/text>/);
  const next = structuredClone(data);
  next.at++;
  delete next.books.M1.pos.ETH;
  next.books.M1.closed.push({ ...p, exit_time: next.at, exit: 98, exit_reason: 'Stop', pnl: -2.2 });
  ui.update(next);
  assert.match(ui.nodes.feed.innerHTML, /Sold ETH/);
  assert.match(ui.nodes.chart.innerHTML, />S<\/text>/);
  assert.match(ui.nodes['focus-detail'].innerHTML, /-\$2\.20/);
});

test('missing, unreadable, stale and final snapshots are distinct', () => {
  const data = fixture();
  delete data.monitor;
  data.at = at - 300;
  const ui = dashboard(data);
  assert.match(ui.nodes.health.innerHTML, /Stale/);
  assert.match(ui.nodes.chart.innerHTML, /No current candles/);
  ui.update(null);
  assert.match(ui.nodes.health.innerHTML, /Offline/);
  ui.update({ ...data, at, feeds: 0 });
  assert.match(ui.nodes.health.innerHTML, /No feeds/);
  ui.update({ ...data, at, done: true });
  assert.match(ui.nodes.health.innerHTML, /Trial ended/);
});
