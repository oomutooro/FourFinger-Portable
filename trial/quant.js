'use strict';

// The baseline keeps trading at full size, even while the shadow reduces exposure.
function replayRisk(fills, groupOf, asOf) {
  const exits = fills.filter((p) => p.closed <= asOf).sort((a, b) => a.closed - b.closed);
  const history = new Map();
  const key = (p) => JSON.stringify([groupOf(p.symbol), p.rule, p.side]);
  let next = 0;
  return [...exits]
    .sort((a, b) => a.opened - b.opened)
    .map((p) => {
      if (!Number.isFinite(p.pnl) || !(p.opened > 0 && p.opened <= p.closed) || !groupOf(p.symbol))
        throw new Error('Incomplete study fill');
      while (next < exits.length && exits[next].closed < p.opened) {
        const past = exits[next++];
        const id = key(past);
        const bucket = history.get(id) || { n: 0, net: 0 };
        bucket.n++;
        bucket.net += past.pnl;
        history.set(id, bucket);
      }
      const prior = history.get(key(p));
      const ready = (prior?.n || 0) >= 20;
      return { ...p, ready, size: ready && prior.net <= 0 ? 0.5 : 1 };
    });
}

function riskSummary(rows) {
  const n = rows.length;
  if (!n) return null;
  const reduced = rows.filter((p) => p.size < 1).length;
  const factor = 1 - reduced / (2 * n);
  const ordered = [...rows].sort((a, b) => a.closed - b.closed);
  function metrics(size) {
    const values = ordered.map((p) => p.pnl * size(p));
    let net = 0,
      peak = 0,
      drawdown = 0;
    values.forEach((value, i) => {
      net += value;
      // Simultaneous exits are one realization, regardless of symbol iteration order.
      if (ordered[i + 1]?.closed === ordered[i].closed) return;
      peak = Math.max(peak, net);
      drawdown = Math.max(drawdown, peak - net);
    });
    const k = Math.ceil(n * 0.05);
    const tail =
      n < 20
        ? null
        : values
            .sort((a, b) => a - b)
            .slice(0, k)
            .reduce((sum, x) => sum + x, 0) / k;
    return { net, drawdown, tail };
  }
  return {
    n,
    ready: rows.filter((p) => p.ready).length,
    reduced,
    factor,
    base: metrics(() => 1),
    shadow: metrics((p) => p.size),
    flat: metrics(() => factor),
  };
}

if (typeof window !== 'undefined') window.quant = { replayRisk, riskSummary };
if (typeof module !== 'undefined') module.exports = { replayRisk, riskSummary };

if (typeof require !== 'undefined' && require.main === module) {
  const fs = require('node:fs');
  const read = (name) => fs.readFileSync(require('node:path').join(__dirname, name), 'utf8');
  const assets = JSON.parse(read('markets.js').replace(/^window\.markets=/, '')).assets;
  const results = [];
  for (const source of ['markets', 'crypto']) {
    const book = JSON.parse(read('forward-' + source + '.json'));
    const group = (symbol) => (source === 'crypto' ? 'Crypto' : assets[symbol]?.group);
    const replay = replayRisk(book.closed, group, book.at);
    const rows = process.argv.includes('--new')
      ? replay.filter((p) => p.opened >= Date.parse('2026-12-29T13:00:00Z') / 1000)
      : replay;
    console.log(source, new Date(book.at * 1000).toISOString());
    const sets = new Map([[source, rows]]);
    for (const p of rows) {
      for (const id of [
        ...(source === 'markets' ? [group(p.symbol)] : []),
        source + '/' + p.rule,
        ...(p.symbol === 'XAUUSD' ? ['XAUUSD'] : []),
      ]) {
        if (!sets.has(id)) sets.set(id, []);
        sets.get(id).push(p);
      }
    }
    for (const [label, trades] of sets) {
      const r = riskSummary(trades);
      if (!r) continue;
      const pair = (k) => [r.base[k], r.shadow[k]].map((v) => v?.toFixed(3) ?? '-').join(' / ');
      results.push({
        label,
        n: r.n,
        ready: r.ready,
        half: r.reduced,
        net: pair('net'),
        flatNet: r.flat.net.toFixed(3),
        drawdown: pair('drawdown'),
        worst5: pair('tail'),
      });
    }
  }
  if (results.length) console.table(results);
  else console.log('No completed trades for the selected entry period.');
}
