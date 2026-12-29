'use strict';

window.technicals = (() => {
  // Each row is [UTC bar open, open, high, low, close, optional EMA 50, optional EMA 20].
  const mean = (xs) => xs.reduce((a, b) => a + b, 0) / xs.length;
  const sma = (xs, n) => xs.map((_, i) => (i + 1 < n ? null : mean(xs.slice(i + 1 - n, i + 1))));
  function ema(xs, n) {
    let v = xs[0];
    return xs.map((x) => (v += (2 / (n + 1)) * (x - v)));
  }
  // EMA periods count completed candles, irrespective of the selected timeframe.
  function emaPair(rows, forming = false) {
    if (!Array.isArray(rows)) return null;
    const closed = forming ? rows.slice(0, -1) : rows;
    const closes = closed.map((r) => r?.[4]);
    if (closes.length < 9 || closes.some((v) => !Number.isFinite(v) || v <= 0)) return null;
    const five = ema(closes, 5),
      eight = ema(closes, 8);
    const line = (n, i) =>
      closed.every((r) => Number.isFinite(r[i])) ? closed.map((r) => r[i]) : ema(closes, n);
    const twenty = line(20, 6),
      fifty = line(50, 5);
    const order = [five, eight, twenty, fifty].map((xs) => xs.at(-1));
    const aligned = (side) => order.slice(1).every((v, i) => side * (order[i] - v) > 0);
    const crosses = [];
    for (let i = 8; i < closes.length; i++) {
      const before = five[i - 1] - eight[i - 1],
        after = five[i] - eight[i];
      if ((before <= 0 && after > 0) || (before >= 0 && after < 0)) {
        crosses.push({ index: i, up: after > 0, age: closes.length - 1 - i, at: rows[i][0] });
      }
    }
    return {
      five,
      eight,
      twenty,
      fifty,
      bias: closed.length < 50 ? 0 : aligned(1) ? 1 : aligned(-1) ? -1 : 0,
      crosses,
      last: crosses.at(-1),
      direction: Math.sign(five.at(-1) - eight.at(-1)),
    };
  }
  function wilder(xs, n = 14) {
    let v = mean(xs.slice(0, n));
    return [v, ...xs.slice(n).map((x) => (v += (x - v) / n))];
  }
  function momentum(rows) {
    const gains = [],
      losses = [],
      ranges = [],
      plus = [],
      minus = [];
    for (let i = 1; i < rows.length; i++) {
      const [, , h, l, c] = rows[i],
        [, , h0, l0, c0] = rows[i - 1];
      gains.push(Math.max(0, c - c0));
      losses.push(Math.max(0, c0 - c));
      ranges.push(Math.max(h - l, Math.abs(h - c0), Math.abs(l - c0)));
      const up = h - h0,
        down = l0 - l;
      plus.push(up > down && up > 0 ? up : 0);
      minus.push(down > up && down > 0 ? down : 0);
    }
    const gain = wilder(gains).at(-1),
      loss = wilder(losses).at(-1);
    const pos = wilder(plus),
      neg = wilder(minus);
    const dx = pos.map((x, i) => (x + neg[i] === 0 ? 0 : (100 * Math.abs(x - neg[i])) / (x + neg[i])));
    return {
      rsi: gain + loss === 0 ? 50 : (100 * gain) / (gain + loss),
      adx: wilder(dx).at(-1),
      atr: wilder(ranges).at(-1),
    };
  }
  function pivots(rows, col, sign) {
    const out = [];
    for (let i = 2; i < rows.length - 2; i++) {
      const value = rows[i][col];
      if (
        [-2, -1, 1, 2].every((j) => sign * (value - rows[i + j][col]) >= 0) &&
        sign * (value - rows[i + 1][col]) > 0
      )
        out.push(value);
    }
    return out;
  }
  function mapLevels(rows, atr, close) {
    const highs = pivots(rows, 2, 1),
      lows = pivots(rows, 3, -1);
    const group = (xs, sign, prefix) => {
      const result = [];
      for (const v of xs.filter((x) => sign * (x - close) > 0).sort((a, b) => sign * (a - b))) {
        const prior = result.at(-1);
        if (prior && Math.abs(prior.value - v) < atr * 0.4) {
          prior.value = (prior.value * prior.touches + v) / (prior.touches + 1);
          prior.touches++;
        } else result.push({ value: v, name: prefix + (result.length + 1), touches: 1 });
      }
      return result.slice(0, 3);
    };
    return { support: group(lows, -1, 'S'), resistance: group(highs, 1, 'R'), highs, lows };
  }
  function pattern(rows, levels) {
    const [, o, , , c] = rows.at(-1),
      [, p, , , q] = rows.at(-2);
    if (q < p && c > o && o <= q && c >= p) return 'Bullish engulfing body';
    if (q > p && c < o && o >= q && c <= p) return 'Bearish engulfing body';
    const { highs: h, lows: l } = levels;
    if (h.at(-1) > h.at(-2) && l.at(-1) > l.at(-2)) return 'Higher swing highs and lows';
    if (h.at(-1) < h.at(-2) && l.at(-1) < l.at(-2)) return 'Lower swing highs and lows';
    return 'No clear swing pattern';
  }
  function analyze(rows) {
    if (
      !Array.isArray(rows) ||
      rows.length < 50 ||
      rows.some(
        (row, i) =>
          !Array.isArray(row) ||
          row.length < 5 ||
          !row.slice(0, 5).every(Number.isFinite) ||
          (i > 0 && row[0] <= rows[i - 1][0]) ||
          row[3] <= 0 ||
          row[2] < Math.max(row[1], row[4]) ||
          row[3] > Math.min(row[1], row[4]),
      )
    )
      return null;
    const c = rows.map((r) => r[4]),
      close = c.at(-1),
      fast = sma(c, 20),
      slow = sma(c, 50);
    const e26 = ema(c, 26),
      macd = ema(c, 12).map((v, i) => v - e26[i]);
    const signal = ema(macd, 9),
      hist = macd.at(-1) - signal.at(-1);
    const width = 2 * Math.sqrt(mean(c.slice(-20).map((x) => (x - fast.at(-1)) ** 2)));
    const percentB = width === 0 ? null : (100 * (close - fast.at(-1) + width)) / (2 * width);
    const { rsi, adx, atr } = momentum(rows);
    const levels = mapLevels(rows, atr, close);
    const evidence = [
      [Math.sign(close - fast.at(-1)), 'Close vs SMA 20'],
      [Math.sign(close - slow.at(-1)), 'Close vs SMA 50'],
      [Math.sign(hist), 'MACD vs signal line'],
      [rsi > 55 ? 1 : rsi < 45 ? -1 : 0, 'RSI vs 45–55 range'],
    ];
    const up = evidence.filter((x) => x[0] > 0).length,
      down = evidence.filter((x) => x[0] < 0).length;
    const bias = up - down >= 2 ? 'Bullish' : down - up >= 2 ? 'Bearish' : 'Mixed';
    return {
      close,
      fast,
      slow,
      macd: macd.at(-1),
      signal: signal.at(-1),
      hist,
      percentB,
      rsi,
      adx,
      atr,
      levels,
      pattern: pattern(rows, levels),
      evidence,
      up,
      down,
      bias,
    };
  }
  function zones(rows) {
    if (!rows || rows.length < 20) return null;
    const bars = rows.slice(-20);
    const lo = Math.min(...bars.map((r) => r[3]));
    const hi = Math.max(...bars.map((r) => r[2]));
    const atr = mean(bars.slice(6).map((r, i) =>
      Math.max(r[2], bars[i + 5][4]) - Math.min(r[3], bars[i + 5][4])));
    if (![lo, hi, atr].every(Number.isFinite) || atr <= 0 || lo <= 0.5 * atr || hi - lo <= 0.7 * atr) return null;
    return [
      { name: 'Buy', low: lo, high: lo + 0.35 * atr, stop: lo - 0.5 * atr, color: '#4bdfb8' },
      { name: 'Sell', low: hi - 0.35 * atr, high: hi, stop: hi + 0.5 * atr, color: '#ff818e' },
    ];
  }
  return { analyze, emaPair, zones };
})();
