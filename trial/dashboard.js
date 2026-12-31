'use strict';

const $ = (id) => document.getElementById(id);
const agents = ['trend', 'bounce', 'breakout'];
const fallbackMinutes = { M1: 1, M5: 5, M15: 15, M30: 30, H1: 60 };
const usd = new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' });
const esc = (value) =>
  String(value ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
const time = (at) => new Date(at * 1000).toLocaleTimeString('en-GB', { hour12: false });
const date = (at) => new Date(at * 1000).toLocaleDateString('en-GB', { day: 'numeric', month: 'short' });
const stamp = (at) => `${date(at)} · ${time(at)}`;
const money = (value) => usd.format(value);
const tone = (value) => (value < 0 ? 'down' : value > 0 ? 'up' : '');
function pnl(value) {
  const cents = Math.abs(value);
  const amount =
    cents > 0 && cents < 0.01
      ? (value < 0 ? '-' : '') + (cents < 0.0001 ? '&lt;$0.0001' : '$' + cents.toFixed(4))
      : money(value);
  return `<span class="${tone(value)}">${value > 0 ? '+' : ''}${amount}</span>`;
}
const cap = (value) => esc(value[0].toUpperCase() + value.slice(1));
function price(x) {
  if (!Number.isFinite(x)) return '—';
  const digits = x >= 100 ? 2 : x >= 1 ? 4 : 6;
  return x.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: digits });
}
const pct = (x) => `<span class="${tone(x)}">${x > 0 ? '+' : ''}${x.toFixed(2)}%</span>`;
const empty = (text) => `<p class="empty">${esc(text)}</p>`;
const glyphs = {
  trend: 'M3 18l7-8 4 4 7-9m-7 0h7v7',
  bounce: 'M2 5l5 13 5-9 4 6 6-11',
  breakout: 'M3 19l6-6 4 3 7-13M2 9h4m3 0h3m7 0h3',
  buy: 'M5 19 19 5M6 5h13v13',
  sell: 'M19 5 5 19M18 19H5V6',
  skip: 'M4 12h16M12 3a9 9 0 1 0 .01 0',
  scan: 'M3 8V4h4m10 0h4v4M3 16v4h4m10 0h4v-4M2 12h5l3-4 4 8 3-4h5',
  wallet: 'M20 8V6H5a2 2 0 0 1 0-4h12v4M3 4v15a2 2 0 0 0 2 2h15v-5M21 11h-5a2.5 2.5 0 0 0 0 5h5z',
  returns: 'M3 3v17h18M7 14l4-5 4 3 6-7',
  broadcast: 'M12 10a2 2 0 1 1-.01 0M7.5 7.5a6.4 6.4 0 0 0 0 9m9 0a6.4 6.4 0 0 0 0-9M5 5a10 10 0 0 0 0 14m14 0a10 10 0 0 0 0-14',
  instrument: 'M4 19v-6h3v6zm7 0V4h3v15zm7 0V9h3v10z',
};
const icon = (name) =>
  `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${glyphs[name]}"/></svg>`;
function table(head, rows, message) {
  if (!rows.length) return empty(message);
  return `<div class="scroll"><table><thead><tr>${head
    .split('|')
    .map((x) => `<th>${x}</th>`)
    .join('')}</tr></thead>
    <tbody>${rows.map(({ cells, selected }) => `<tr${selected ? ' class="selected"' : ''}>${cells.map((v) => `<td>${v}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
}
const row = (...cells) => ({ cells });
const focusPair = (f, s) => `data-frame="${esc(f)}" data-pair="${esc(s)}"`;
const pairButton = (f, s) => `<button ${focusPair(f, s)}>${esc(s)}/USDT</button>`;

let state,
  symbol,
  frame = 'M1',
  view = window.worldUI ? 'world' : 'monitor',
  filter = 'all';
const isWorldView = () => ['world', 'analysis', 'flow'].includes(view);
const combinedView = () => view === 'intelligence' || view === 'scorecard';
if (['#analysis', '#flow', '#intelligence', '#scorecard'].includes(window.location?.hash))
  view = window.location.hash.slice(1);
if (['#review-m1', '#ema-watch', '#parallel'].includes(window.location?.hash)) view = 'intelligence';
if (window.location?.hash === '#crypto') view = 'monitor';
let loading = false,
  readError = '',
  events = [];
let focused = null,
  following = true;
const book = () => state.books[frame];
const minutes = () => state.monitor?.minutes || fallbackMinutes;
const markets = () => state.monitor?.markets[frame] || {};
const coins = () => state.monitor?.coins || Object.keys(book().seen);
const now = () => Math.floor(Date.now() / 1000);
const intelligence = window.strategyUI?.create({
  $,
  esc,
  cap,
  stamp,
  date,
  now,
  table,
  row,
  pnl,
  price,
});
const age = () => now() - state.at;
const expired = () => state.done || now() >= state.end;
const stale = () => age() > 150 || age() < -10;
const available = () => !expired() && !stale() && !readError;
const risk = (a) =>
  state.done
    ? 'Finished'
    : a.halt
      ? 'Halted'
      : a.pause
        ? 'Paused'
        : state.frozen?.includes(frame)
          ? 'Entries frozen'
          : '';
function actionLabel(e) {
  if (e.kind === 'skip') return e.side === -1 ? 'Blocked short' : 'Blocked';
  if (e.side === -1) return e.kind === 'sell' ? 'Covered' : 'Shorted';
  return e.kind === 'sell' ? 'Sold' : 'Bought';
}
window.tradeLabel = actionLabel;
function openPL(p) {
  if (p.side === -1) {
    const fee = state.monitor?.fee ?? 0.001;
    return p.qty * (p.entry * (1 - fee) - p.mark * (1 + (state.monitor?.slip ?? 0.0005)) * (1 + fee));
  }
  return (
    p.qty * p.mark * (1 - (state.monitor?.fee ?? 0.001)) * (1 - (state.monitor?.slip ?? 0.0005)) - p.cost
  );
}

// Rebuild actual entries from positions as well as signals so older trades retain their entry marker.
function collectEvents() {
  const items = [];
  for (const [f, a] of Object.entries(state.books)) {
    for (const p of [...a.closed, ...Object.values(a.pos)]) {
      const common = { f, s: p.symbol, agent: p.agent, side: p.side ?? 1 };
      items.push({
        ...common,
        kind: 'buy',
        at: p.entry_time,
        fill: p.entry,
        reason: p.reason,
        stop: p.stop,
      });
      if (p.exit_time)
        items.push({
          ...common,
          kind: 'sell',
          at: p.exit_time,
          fill: p.exit,
          reason: p.exit_reason,
          pnl: p.pnl,
        });
    }
    for (const [at, s, agent, reason, side = 1] of a.signals) {
      if (reason !== 'Enter') items.push({ f, s, agent, at, kind: 'skip', reason, side });
    }
  }
  return items.sort((a, b) => b.at - a.at);
}
function visibleEvents() {
  const selected = $('scope').value === 'selected';
  return events.filter(
    (e) =>
      (!selected || e.f === frame) &&
      (filter === 'all' || (filter === 'trades' ? e.kind !== 'skip' : e.kind === 'skip')),
  );
}
function setFollowing(enabled) {
  following = enabled;
  $('follow').setAttribute('aria-checked', String(enabled));
}
function followEvent(since = 0) {
  if (!following || view !== 'monitor') return;
  const latest = visibleEvents().find((e) => e.at > since);
  if (!latest) return;
  focused = latest;
  frame = latest.f;
  symbol = latest.s;
  $('feed').scrollTop = 0;
}
function frameCoverage(f) {
  const items = Object.values(state.monitor?.markets?.[f] || {});
  if (!items.length) return '';
  const checks = items.filter((t) => t.costCheck);
  if (!checks.length) return '';
  const detail = state.frozen?.includes(f)
    ? `${items.length} pairs · Entries frozen`
    : `Buy costs · ${checks.filter((t) => passesCosts(t.costCheck)).length}/${checks.length} pairs pass`;
  return `<span class="frame-checks">${detail}</span>`;
}
function renderFrames() {
  $('frames').innerHTML = Object.entries(state.books)
    .map(
      ([f, a]) => `
    <button class="frame" data-frame="${esc(f)}" aria-pressed="${frame === f}" title="Net P&amp;L since the $10,000 start">
      <span class="row"><span class="inline"><strong>${esc(f)}</strong><small>${state.frozen?.includes(f) ? '<span class="warn">Frozen</span>' : minutes()[f] + ' min'}</small></span>
        <small class="closed">${a.closed.length} closed</small></span>
      <span class="row"><b>${pnl(a.nav - 10000)}</b><small class="${Object.keys(a.pos).length ? 'up' : ''}">${Object.keys(a.pos).length} open</small></span>
      ${frameCoverage(f)}
    </button>`,
    )
    .join('');
}
function renderHealth() {
  if (view === 'scorecard') {
    const market = window.worldUI.snapshot();
    const issues = window.scorecard.health(state, market.data?.book, now(), readError, market.error);
    $('health').textContent = issues.length ? 'Check data' : 'Saved results';
    $('age').textContent = state && market.data ? stamp(Math.min(state.at, market.data.book.at)) : '';
    $('warning').hidden = !issues.length;
    $('warning').textContent = issues.join(' ');
    return;
  }
  if (view === 'intelligence') return intelligence.health(state, readError, window.worldUI.snapshot());
  if (isWorldView()) return window.worldUI.health();
  if (!state) {
    $('health').textContent = readError || 'Loading snapshot…';
    $('warning').hidden = !readError;
    $('warning').textContent = readError;
    return;
  }
  let label = 'Live',
    color = 'up',
    warning = '';
  if (readError) {
    label = 'Offline';
    color = 'down';
    warning = readError + ' Showing the last readable snapshot.';
  } else if (expired()) {
    label = 'Trial ended';
    color = 'muted';
    warning = state.done
      ? 'Final paper results. Monitoring has ended.'
      : 'The trial deadline has passed. Showing the last saved checkpoint.';
  } else if (stale()) {
    label = 'Stale';
    color = 'down';
    warning =
      age() < 0
        ? 'Snapshot time is in the future. Check the system clock.'
        : 'No recent worker update. Check the scheduled task and connection. Prices and checks below are from the last snapshot.';
  } else if (!state.feeds) {
    label = 'No feeds';
    color = 'down';
    warning =
      'The worker checked in without fresh market data. Saved position marks may be out of date.';
  } else if (state.feeds < 50) {
    label = 'Partial';
    color = 'warn';
    warning = 'Some feeds are missing. The scanner flags pairs that the worker could not check.';
  }
  if (!state.monitor && !expired())
    warning +=
      ' ' +
      (state.monitor_error ||
        'Waiting for market details from the updated worker. Saved trades remain available.');
  const health = `<b class="${color}">${label}</b><span>${state.feeds}/50 feeds</span>`;
  if ($('health').innerHTML !== health) $('health').innerHTML = health;
  $('age').textContent =
    age() >= 0 && age() < 120 && !expired() ? `Updated ${age()}s ago` : stamp(state.at);
  $('warning').hidden = !warning;
  $('warning').textContent = warning.trim();
  const next = $('next');
  if (next) {
    const period = minutes()[frame] * 60;
    const left = (Math.floor(state.at / period) + 1) * period - now();
    next.textContent =
      !available() || !state.feeds
        ? `As of ${time(state.at)}`
        : left <= 0
          ? 'Awaiting scan'
          : `Bar closes in ${Math.floor(left / 60)}:${String(left % 60).padStart(2, '0')}`;
  }
}

function refresh() {
  if (combinedView()) window.worldUI.refresh();
  if (isWorldView()) return window.worldUI.refresh();
  if (loading) return;
  loading = true;
  $('refresh').classList.add('busy');
  const script = document.createElement('script');
  window.trial = null;
  function finish() {
    loading = false;
    script.remove();
    $('refresh').classList.remove('busy');
    const data = window.trial;
    if (!data?.books?.M1 || !Number.isFinite(data.at)) {
      readError = 'Cannot read snapshot.js. Retrying in 5 seconds.';
      renderHealth();
      return;
    }
    readError = '';
    if (state?.at !== data.at || state?.done !== data.done) {
      const previous = state?.at || 0;
      state = data;
      events = collectEvents();
      followEvent(previous);
      if (!symbol) {
        const open = Object.values(book().pos).sort((x, y) => y.entry_time - x.entry_time);
        symbol = open[0]?.symbol || events.find((e) => e.f === frame)?.s || 'BTC';
      }
      render();
    } else renderHealth();
  }
  script.src = 'snapshot.js?at=' + Date.now();
  script.onload = script.onerror = finish;
  document.head.appendChild(script);
}

function renderChart() {
  if (!state || view !== 'monitor') return;
  const plot = $('chart'),
    m = markets()[symbol];
  if (!m) {
    $('chart-blocks').hidden = true;
    $('chart-ema').hidden = true;
    $('chart-zones').hidden = true;
    $('chart-parallel').hidden = true;
    plot.innerHTML = empty(`No current candles for ${symbol}/USDT · ${frame}.`);
    plot.onpointermove = plot.onpointerleave = null;
    return;
  }
  drawCandles(plot, m, symbol, frame, minutes()[frame] * 60, events, book().pos[symbol]);
}
function drawCandles(
  plot,
  m,
  symbol,
  frame,
  step,
  events,
  p,
  closedOnly = false,
  formatPrice = price,
  study = null,
) {
  const w = plot.clientWidth,
    h = plot.clientHeight;
  if (!w || !h) return;
  const candles = m.candles.slice(-(study?.bars || (w < 500 ? 32 : 64)));
  const fills = events.filter((e) => e.f === frame && e.s === symbol);
  const markers = candles.map(([t]) => fills.filter((e) => e.at >= t && e.at < t + step));
  const blocks = $(plot.id + '-blocks');
  const showBlocks = blocks.getAttribute('aria-pressed') === 'true';
  blocks.hidden = !markers.some((list) => list.some((e) => e.kind === 'skip'));
  blocks.title = (showBlocks ? 'Hide' : 'Show') + ' blocked markers on this chart';
  blocks.onclick = () => {
    blocks.setAttribute('aria-pressed', String(!showBlocks));
    drawCandles(plot, m, symbol, frame, step, events, p, closedOnly, formatPrice, study);
  };
  const lines = study ? [...study.lines] : [];
  const sourceView = closedOnly ? window.worldUI?.snapshot().data : state;
  const studyLink = $(plot.id + '-parallel');
  const result = sourceView?.parallel?.series[symbol + ':' + frame];
  const group = closedOnly ? sourceView?.assets[symbol]?.group : 'Crypto';
  const rows = closedOnly ? m.candles : m.candles.slice(0, -1);
  const zoneButton = $(plot.id + '-zones');
  const bands = window.technicals?.zones?.(rows);
  const zonesOn = zoneButton.getAttribute('aria-pressed') === 'true';
  const zones = zonesOn && bands ? bands : [];
  zoneButton.hidden = !bands;
  if (bands) {
    const watch = sourceView?.learning?.zones;
    const scan = watch?.series[symbol + ':' + frame];
    const held = watch?.open[symbol];
    const status = held?.frame === frame
      ? `Paper ${held.side > 0 ? 'long' : 'short'} · Entry ${formatPrice(held.entry)} · SL ${formatPrice(held.stop)} · Target ${formatPrice(held.target)}`
      : scan?.end === rows.at(-1)[0] + step ? scan.status : 'Chart only';
    const saved = sourceView?.learning?.done || now() - (scan?.at || now()) > 150;
    zoneButton.innerHTML = zonesOn
      ? bands.map((z) => `<span style="color:${z.color}"><b>${z.name} zone</b> ${formatPrice(z.low)} – ${formatPrice(z.high)} · SL ${formatPrice(z.stop)}</span>`).join('') +
        `<small>Suggested levels · ${saved ? 'Saved · ' : ''}${esc(status)} · Hide zones</small>`
      : 'Show buy and sell zones + stops';
    zoneButton.title = '20 closed bars · Zone width 0.35 ATR · Indicative stop 0.5 ATR beyond the extreme. Select to toggle.';
    zoneButton.onclick = () => {
      zoneButton.setAttribute('aria-pressed', String(!zonesOn));
      drawCandles(plot, m, symbol, frame, step, events, p, closedOnly, formatPrice, study);
    };
  }
  studyLink.hidden = !result || result.end !== rows.at(-1)?.[0] + step;
  if (!studyLink.hidden) {
    const reason = window.forwardUI.decision(result, rows);
    const count = Object.keys(result.pos).length;
    studyLink.innerHTML = `<span>Four EMA test · ${esc(reason)}</span><b>${count} open tests · Inspect ↗</b>`;
    studyLink.onclick = () => {
      view = 'intelligence';
      document.title = 'Four Finger · Parallel tests';
      render();
      intelligence.inspectTests(group, symbol, frame);
      refresh();
      window.scrollTo?.({ top: 0 });
    };
  }
  const pair = window.technicals?.emaPair(m.candles, !closedOnly);
  const toggle = $(plot.id + '-ema');
  toggle.hidden = !pair;
  if (pair) {
    const visible = toggle.getAttribute('aria-pressed') === 'true';
    const { last, direction } = pair;
    const position = direction > 0 ? '5 above 8' : direction < 0 ? '5 below 8' : '5 equals 8';
    const age = last
      ? ` · ${last.up ? 'Up' : 'Down'} cross ${last.age ? last.age + ' bar' + (last.age === 1 ? '' : 's') + ' ago' : 'on last close'}`
      : '';
    const order = pair.bias > 0 ? 'Bullish order' : pair.bias < 0 ? 'Bearish order' : 'Mixed order';
    toggle.innerHTML = `<b>EMA 5 · ${formatPrice(pair.five.at(-1))}</b><b>EMA 8 · ${formatPrice(pair.eight.at(-1))}</b><b>EMA 20 · ${formatPrice(pair.twenty.at(-1))}</b><b>EMA 50 · ${formatPrice(pair.fifty.at(-1))}</b><span>${order} · ${position}${age}</span><span>${visible ? 'Hide' : 'Show'} lines</span>`;
    toggle.title = 'Completed candles only' + (last ? ` · Last cross at ${stamp(last.at + step)}` : '');
    toggle.onclick = () => {
      toggle.setAttribute('aria-pressed', String(!visible));
      drawCandles(plot, m, symbol, frame, step, events, p, closedOnly, formatPrice, study);
    };
    if (visible) {
      const align = (xs) => (closedOnly ? xs : [...xs, null]);
      lines.push(
        { name: 'EMA 5', points: align(pair.five), color: 'var(--ema-five)' },
        { name: 'EMA 8', points: align(pair.eight), color: 'var(--ema-eight)' },
        { name: 'EMA 20', points: align(pair.twenty), color: 'var(--ema-twenty)' },
      );
      lines.push({ name: 'EMA 50', points: align(pair.fifty), color: 'var(--lavender)' });
    }
  }
  const values = candles.flatMap((c) => [c[2], c[3]]);
  for (const curve of lines) values.push(...curve.points.slice(-candles.length).filter(Number.isFinite));
  values.push(m.mark);
  for (const z of zones) values.push(z.stop);
  if (p) values.push(p.stop, p.entry);
  const low = Math.min(...values),
    high = Math.max(...values);
  const range = high - low || high * 0.002 || 0.001;
  const decimals = Math.max(2, Math.min(8, 1 - Math.floor(Math.log10(range / 4))));
  const axis = (value) =>
    value.toLocaleString('en-US', { minimumFractionDigits: decimals, maximumFractionDigits: decimals });
  const right = w - Math.max(64, axis(high).length * 7 + 12) - (study?.levels.length ? 20 : 0);
  const top = 22,
    bottom = h - 43,
    dx = (right - 6) / candles.length;
  const x = (i) => 3 + (i + 0.5) * dx;
  const y = (value) => bottom - ((value - low) / range) * (bottom - top);
  const width = Math.max(1, dx * 0.64);
  let svg = `<svg viewBox="0 0 ${w} ${h}" role="img" aria-label="${esc(symbol)} ${esc(frame)} candlesticks with ${study ? 'technical overlays' : 'EMA 50 and simulated fills'}">`;
  const line = (x1, y1, x2, y2, color, dash = '') =>
    `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${color}" stroke-dasharray="${dash || 'none'}"/>`;
  const label = (a, b, text, color = 'var(--muted)', anchor = 'middle') =>
    `<text x="${a}" y="${b}" text-anchor="${anchor}" fill="${color}">${esc(text)}</text>`;
  // Keep price tags in price order. Move the labels, never the plotted levels.
  const tags = (study?.levels || [])
    .filter((l) => l.value >= low && l.value <= high)
    .map((l) => ({ ...l, at: y(l.value) }));
  const markTag = { at: y(m.mark) };
  const ordered = [...tags, markTag].sort((a, b) => a.at - b.at);
  let nextY = 11;
  for (const tag of ordered) {
    tag.dest = Math.max(tag.at, nextY);
    nextY = tag.dest + 21;
  }
  nextY = bottom + 10;
  for (const tag of ordered.reverse()) {
    tag.dest = Math.min(tag.dest, nextY);
    nextY = tag.dest - 21;
  }
  for (let i = 0; i <= 4; i++) {
    const value = low + (range * i) / 4;
    svg += line(0, y(value), right, y(value), 'var(--grid)');
    if (ordered.every((tag) => Math.abs(y(value) - tag.dest) > 17))
      svg += label(w - 6, y(value) + 4, axis(value), 'var(--muted)', 'end');
  }
  const stride = Math.ceil(candles.length / Math.max(3, Math.floor(right / 85)));
  for (let i = 2; i < candles.length - 1; i += stride) {
    const t = candles[i][0];
    svg += line(x(i), 5, x(i), bottom + 13, 'var(--grid)');
    svg += label(
      Math.max(22, Math.min(right - 15, x(i))),
      h - 6,
      step >= 14400 ? date(t) : time(t).slice(0, 5),
    );
  }
  const priceNotes = [];
  for (const z of zones) {
    const bandY = y(z.high), bandHeight = Math.max(2, y(z.low) - bandY);
    const name = z.name.toUpperCase();
    svg += `<g><title>${name} zone · ${formatPrice(z.low)} – ${formatPrice(z.high)} · SL ${formatPrice(z.stop)}</title>
      <rect x="0" y="${bandY}" width="${right}" height="${bandHeight}" fill="${z.color}" opacity=".15"/></g>`;
    svg += line(0, bandY, right, bandY, z.color, '2 5');
    svg += line(0, y(z.low), right, y(z.low), z.color, '2 5');
    svg += line(0, y(z.stop), right, y(z.stop), z.color, '8 5');
    const offset = z.name === 'Buy' ? 13 : -5;
    priceNotes.push(label(right - 4, y(z.stop) + offset, name + ' SL ' + formatPrice(z.stop), z.color, 'end'));
  }
  if (p) {
    for (const [tag, value, color] of [
      ['Entry', p.entry, 'var(--blue)'],
      ['Stop (position)', p.stop, 'var(--red)'],
    ]) {
      svg += line(0, y(value), right, y(value), color, '4 4');
      const source = p.frame && p.frame !== frame ? p.frame + ' ' : '';
      priceNotes.push(label(3, y(value) - 5, source + tag + ' ' + formatPrice(value), color, 'start'));
    }
  }
  candles.forEach(([, op, hi, lo, close], i) => {
    const color = close >= op ? 'var(--mint)' : 'var(--red)';
    svg += line(x(i), y(hi), x(i), y(lo), color);
    svg += `<rect x="${x(i) - width / 2}" width="${width}" y="${Math.min(y(op), y(close))}" height="${Math.max(1, Math.abs(y(op) - y(close)))}" rx=".8" fill="${color}"/>`;
  });

  for (const curve of lines) {
    const points = curve.points
      .slice(-candles.length)
      .map((v, i) => (Number.isFinite(v) ? `${x(i)},${y(v)}` : ''))
      .join(' ');
    svg += `<polyline points="${points}" stroke="${curve.color}" stroke-width="1.6" fill="none"/>`;
  }
  if (study) {
    for (const level of tags) {
      const height = level.at,
        dest = level.dest,
        c = level.name.startsWith('S') ? '#4bdfb8' : '#ff818e';
      svg += line(0, height, right, height, c, '5 3');
      svg += line(right - 9, height, right, dest, c);
      svg += `<rect x="${right}" y="${dest - 9}" width="${w - right}" height="18" fill="${c}" rx="3"/>`;
      svg += label(w - 5, dest + 4, level.name + ' ' + axis(level.value), '#09131e', 'end');
    }
  }
  markers.forEach((group, i) => {
    for (const ev of group) {
      const buy = ev.side === -1 ? ev.kind === 'sell' : ev.kind === 'buy',
        skip = ev.kind === 'skip';
      if (skip && (!showBlocks || ev !== group[0] || group.some((x) => x.kind !== 'skip'))) continue;
      const cy = buy || skip ? y(candles[i][3]) + 11 : y(candles[i][2]) - 11;
      svg += `<g transform="translate(${x(i)},${cy})"><circle r="${skip ? 6 : 8}" fill="${skip ? 'var(--gold)' : buy ? 'var(--mint)' : 'var(--red)'}" stroke="var(--bg)"/>
        <text y="3.5" font-size="10" font-weight="700" text-anchor="middle" fill="#09131e">${skip ? '×' : buy ? 'B' : 'S'}</text></g>`;
    }
  });
  // Analysis marks the last close itself. Compare it with the prior close, as in the caption.
  const reference = candles.at(closedOnly && !study ? -1 : -2)[4];
  const color = m.mark >= reference ? 'var(--mint)' : 'var(--red)';
  svg += line(0, y(m.mark), right, y(m.mark), color, '3 4');
  svg += line(right - 9, markTag.at, right, markTag.dest, color);
  svg += `<rect x="${right}" y="${markTag.dest - 10}" width="${w - right}" height="20" rx="3" fill="${color}"/>`;
  svg += label(w - 6, markTag.dest + 4, axis(m.mark), '#09131e', 'end');
  svg += `<g style="paint-order:stroke;stroke:#12161b;stroke-width:3.5;stroke-linejoin:round;font-weight:600">${priceNotes.join('')}</g>`;
  const crossId = plot.id + '-crosshair',
    tipId = plot.id + '-tip';
  plot.innerHTML =
    svg +
    `</svg><div class="crosshair" id="${crossId}" hidden></div><div class="tip" id="${tipId}" hidden></div>`;
  plot.onpointermove = (e) => {
    const index = Math.min(
      candles.length - 1,
      Math.max(0, Math.floor((e.clientX - plot.getBoundingClientRect().left - 3) / dx)),
    );
    const [t, op, hi, lo, close] = candles[index],
      tip = $(tipId);
    tip.innerHTML =
      `<b>${stamp(t)} ${!closedOnly && index === candles.length - 1 ? '· Forming' : ''}</b>
      <br>Open ${formatPrice(op)} · High ${formatPrice(hi)}<br>Low ${formatPrice(lo)} · Close ${formatPrice(close)}` +
      lines
        .map((l) => {
          const v = l.points.at(index - candles.length);
          return Number.isFinite(v) ? `<br>${l.name} ${formatPrice(v)}` : '';
        })
        .join('') +
      markers[index]
        .map(
          (ev) =>
            `<br>${actionLabel(ev)} · ${ev.kind === 'skip' ? esc(ev.reason) : formatPrice(ev.fill)} · ${time(ev.at)}`,
        )
        .join('');
    tip.hidden = $(crossId).hidden = false;
    $(crossId).style.left = x(index) + 'px';
    tip.style.left =
      Math.max(
        0,
        x(index) + tip.offsetWidth + 16 < w ? x(index) + 12 : x(index) - tip.offsetWidth - 12,
      ) + 'px';
  };
  plot.onpointerleave = () => {
    $(tipId).hidden = $(crossId).hidden = true;
  };
}

function decision(s, i) {
  const m = markets()[s],
    position = book().pos[s];
  if (!m) return ['No data', 'block'];
  if (position?.i === i) return position.pending ? ['Exit pending', 'block'] : ['Holding', 'good'];
  const start = m.candles.at(-1)[0];
  const event = events.find((e) => e.at >= start && e.f === frame && e.s === s && e.agent === agents[i]);
  if (event?.kind === 'sell') return ['Exited', 'exit'];
  if (state.frozen?.includes(frame)) return ['Frozen', 'block'];
  if (event?.kind === 'skip') return ['Blocked', 'block'];
  return m.buy[i]
    ? ['Long signal', 'good']
    : m.shortBuy?.[i]
      ? ['Short signal', 'good']
      : ['No setup', ''];
}
function badge(s, i) {
  const [label, style] = decision(s, i);
  return `<span class="pill ${style}">${label}</span>`;
}
function passesCosts(check) {
  return check.passed && (!check.plan || check.plan.passed);
}
window.costPreview = (id, check, context, period, short) => {
  const el = $(id);
  el.hidden = !check;
  if (!check) return;
  if (!Number.isFinite(check.room)) {
    el.innerHTML = '<span class="warn">Cost check unavailable</span>';
    return;
  }
  const bp = (value) => (Number.isFinite(value) ? value.toFixed(2) + ' bp' : '—');
  const status = c => context || (!c.passed ? 'Too little room' :
    c.plan && !c.plan.passed ? c.plan.reason : 'Passes cost check');
  const preview = (c) => {
    const p = c?.plan;
    if (!p || !Number.isFinite(p.net)) return '';
    const amount = n => '$' + n.toFixed(3);
    return `<div class="row"><span>Gross ${amount(p.gross)}</span><span>Costs ${amount(p.cost)}</span>
      <span>Potential net ${pnl(p.net)}</span><span>Stop risk ${amount(p.risk)}</span>
      <span>Net reward/risk ${p.ratio.toFixed(2)}</span></div>
      <div class="row"><span>Limited by ${esc(p.limit)} · ${price(p.objective)}</span>
      <span>Gross required ≥ ${p.multiple}× costs</span></div>`;
  };
  const expanded = el.querySelector('details')?.open;
  el.innerHTML = `${check.plan ? '<div>Scenario per $100 · Estimated USD, before other entry checks</div>' : ''}
    <div class="row"><strong>Entry costs · ${esc(period)} · Long</strong><b class="${!context && passesCosts(check) ? 'up' : 'warn'}">${esc(status(check))}</b></div>
    <div class="row"><span>Break-even <b>${bp(check.breakEven)}</b></span><span>Required <b>${bp(check.minimum)}</b></span><span>Available <b>${bp(check.room)}</b></span></div>
    ${preview(check)}
    ${short ? `<div class="row"><strong>Short · ${esc(status(short))}</strong><span>Required <b>${bp(short.minimum)}</b></span><span>Available <b>${bp(short.room)}</b></span></div>${preview(short)}` : ''}
    <details ${expanded ? 'open' : ''}><summary>How this is calculated</summary>
      ${check.plan ? '<p>The first check uses volatility. The second caps the move at three ATR less drift or the nearest opposing level. The potential net must cover the stop risk. Actual exits may occur sooner or at a loss.</p>' : ''}
      <p>${esc(check.multiple)} × ATR (14) less ${bp(check.drift)} already moved up since the signal. We require twice the break-even move. Volatility does not predict direction.</p>
      <p>${check.estimated ? 'Assumed' : 'Quoted'} spread ${bp(check.spread)} · Fee ${bp(check.fee)} and slippage ${bp(check.slip)} per side. 1 bp = 0.01%. ${check.estimated ? 'The spread is a screening reserve only.' : ''}</p></details>`;
};
function renderMarket() {
  const pairs = coins();
  if (!pairs.includes(symbol)) symbol = pairs[0] || 'BTC';
  if (
    $('pair').options.length !== pairs.length ||
    pairs.some((s, i) => $('pair').options[i]?.value !== s)
  )
    $('pair').replaceChildren(...pairs.map((s) => new Option(s + '/USDT', s)));
  $('pair').value = symbol;
  const m = markets()[symbol],
    btc = markets().BTC;
  const block = risk(book());
  window.costPreview(
    'crypto-cost',
    m?.costCheck,
    !available() ? 'Saved check' : state.frozen?.includes(frame) ? 'Entries frozen' : '',
    frame,
    m?.shortCost,
  );
  const start = m?.candles.at(-1)[0];
  $('quote').innerHTML = m
    ? `<b>${price(m.mark)}</b><span title="Mark versus previous close">${pct((m.mark / m.candles.at(-2)[4] - 1) * 100)}</span>`
    : '';
  $('legend').innerHTML = `<span>${esc(frame)} · USDT</span>
    <span><b class="up">B</b> Buy</span><span><b class="down">S</b> Sell</span>`;
  const btcRule = btc
    ? `BTC closed at ${price(btc.candles.at(-2)[4])}. Above EMA 200 (${price(btc.slow)}) allows longs. At or below allows shorts.`
    : 'A fresh BTC feed is required for entries.';
  $('gates').innerHTML =
    `<span class="gate" title="${esc(btcRule)}">BTC filter <b class="${btc?.bullish ? 'up' : 'warn'}">${!btc ? 'Unavailable' : btc.bullish ? 'Long' : 'Short'}</b></span>
    <span class="gate">Status <b class="${block ? 'warn' : 'up'}">${esc(block || 'Risk clear')}</b></span>
    ${state.veto ? `<span>News advisory · ${esc(state.veto)}</span>` : ''}
    ${state.frozen?.includes(frame) ? '<span>Quotes and exits remain active</span>' : ''}
    <span>${Object.keys(markets()).length}/${pairs.length} pairs checked</span><span id="next"></span>`;
  $('bar').textContent = m
    ? `${symbol} · ${frame} · Candle closed ${time(start)}`
    : `${symbol} · ${frame}`;
  const holding = book().pos[symbol];
  const detail = $('focus-detail');
  detail.hidden = !holding && !focused;
  if (holding) {
    detail.innerHTML = `<b>${holding.side === -1 ? 'Short' : 'Long'} · ${cap(holding.agent)} · ${holding.pending ? 'Exit pending' : 'Holding'}</b>
      <span>Entry ${price(holding.entry)}</span><span>Stop ${price(holding.stop)}</span>
      <span>${m ? 'Open' : 'Saved'} P&amp;L ${pnl(openPL(holding))}</span>`;
  } else if (focused) {
    const action = actionLabel(focused);
    detail.innerHTML = `<span>${stamp(focused.at)} · ${cap(focused.agent)} · <b>${action}</b>
      ${focused.fill ? price(focused.fill) : ''} · ${esc(focused.reason)}</span>
      ${focused.kind === 'sell' ? pnl(focused.pnl) : ''}`;
  }
  renderChart();
  if (!m) {
    $('strategies').innerHTML = empty('No checks for this pair in the latest snapshot.');
    return;
  }
  const [, , , , close, ema] = m.candles.at(-2);
  const priorClose = m.candles.at(-3)[4];
  const rsi = (x) => (x == null ? '—' : x.toFixed(1));
  const ratio = m.average > 0 ? (m.volume / m.average).toFixed(2) + '×' : '—';
  const checks = [
    [
      [close > ema, `Close above EMA 50 · ${price(ema)}`],
      [ema > m.slow, `EMA 50 above EMA 200`],
      [!m.priorTrend, 'Previous candle outside trend'],
    ],
    [
      [
        m.priorRsi != null && m.priorRsi < 30 && m.rsi >= 30,
        `RSI crosses 30 · ${rsi(m.priorRsi)} → ${rsi(m.rsi)}`,
      ],
      [priorClose < m.priorLower, 'Prior close below lower band'],
      [m.rising, 'EMA 200 rising over 20 bars'],
    ],
    [
      [close > m.high, `Above 20-bar high · ${price(m.high)}`],
      [m.volume > 1.5 * m.average && m.volume > 0, `Volume above 1.5× · ${ratio}`],
      [close > m.slow, `Above EMA 200 · ${price(m.slow)}`],
    ],
  ];
  const exitRules = ['Close below EMA 50', 'Mid-band or RSI 70', 'Close below 10-bar low'];
  $('strategies').innerHTML = agents
    .map((name, i) => {
      const event = events.find(
        (e) => e.at >= start && e.f === frame && e.s === symbol && e.agent === name,
      );
      const position = book().pos[symbol]?.i === i;
      let detail = '';
      const short = position && book().pos[symbol]?.side === -1;
      if (position)
        detail = `Exit rule · ${short ? ['Close above EMA 50', 'Mid-band or RSI 30', 'Close above 10-bar high'][i] : exitRules[i]}${(short ? m.shortSell?.[i] : m.sell[i]) ? ' (triggered)' : ''}`;
      else if (event) detail = `${event.kind === 'sell' ? 'Exit' : 'Decision'} · ${esc(event.reason)}`;
      return `<article class="strategy"><div class="row"><h3>${icon(name)}${cap(name)}</h3>${badge(symbol, i)}</div>
      <small>Long checks · Short signal ${!m.shortBuy ? 'unavailable' : m.shortBuy[i] ? 'met' : 'unmet'}</small>
      <div class="checks">${checks[i].map(([pass, label]) => `<div class="check"><i class="${pass ? 'up' : 'muted'}" aria-label="${pass ? 'Passed' : 'Unmet'}">${pass ? '✓' : '○'}</i>${esc(label)}</div>`).join('')}</div>
      ${detail ? `<div class="detail">${detail}</div>` : ''}</article>`;
    })
    .join('');
}
function renderScanner() {
  const byPair = markets();
  const rows = coins().map((s) => {
    const m = byPair[s];
    const cells = [
      pairButton(frame, s),
      price(m?.mark),
      m ? pct((m.mark / m.candles.at(-2)[4] - 1) * 100) : '—',
      ...agents.map((_, i) => badge(s, i)),
      m ? (m.evaluated ? 'New bar checked' : 'Awaiting next bar') : 'Unavailable',
    ];
    return { cells, selected: s === symbol };
  });
  $('scan-time').textContent = `${frame} · ${stamp(state.at)}`;
  $('scanner').innerHTML = table(
    'Pair|Mark|Since close|Trend|Bounce|Breakout|Entry scan',
    rows,
    'No pairs saved.',
  );
}
function positions(all) {
  const rows = [];
  for (const [f, a] of Object.entries(state.books)) {
    if (!all && frame !== f) continue;
    for (const p of Object.values(a.pos)) {
      const missing = !state.monitor?.markets[f][p.symbol];
      rows.push(
        row(
          pairButton(f, p.symbol),
          esc(f),
          cap(p.agent) + (p.side === -1 ? ' · Short' : ' · Long'),
          stamp(p.entry_time),
          price(p.entry),
          price(p.mark) + (missing ? ' *' : ''),
          price(p.stop),
          pct((p.side ?? 1) * ((p.mark - p.stop) / p.mark) * 100),
          money(p.sizing?.size ?? p.qty * p.entry),
          money(p.sizing?.margin ?? p.qty * p.entry),
          p.plan ? money(p.plan.risk) : '—',
          esc(p.sizing?.tier ?? 'Earlier entry'),
          pnl(openPL(p)),
          p.pending ? 'Exit pending' : missing ? 'Mark unavailable' : 'Open',
        ),
      );
    }
  }
  return (
    `<div class="row"><h2>Open positions <span class="muted">· ${rows.length}</span></h2>
    <small>${all ? 'All timeframes' : esc(frame)} · Estimated P&amp;L after costs</small></div>` +
    table(
      'Pair|Frame|Bot|Opened|Entry|Mark|Stop|To stop|Exposure|Margin|Stop risk|Tier|Open P&L|State',
      rows,
      'No open paper positions.',
    ) +
    (rows.some((r) => r.cells[5].includes('*'))
      ? '<small>* Last saved mark. No fresh quote for this position.</small>'
      : '')
  );
}

function renderFeed() {
  const feed = $('feed'),
    selected = $('scope').value === 'selected';
  const list = visibleEvents();
  const frames = Object.entries(state.monitor?.markets || {}).filter(([f]) => !selected || f === frame);
  const checked = frames.flatMap(([, byPair]) => Object.values(byPair));
  const evaluated = checked.filter((m) => m.evaluated).length;
  const recent = list.filter((e) => e.at === state.at);
  let summary = '';
  if (filter === 'all' && frames.length && !state.done) {
    summary = `<div class="event"><span class="event-icon">${icon('scan')}</span><span class="event-body">
      <span class="row"><b>${selected ? esc(frame) + ' scan' : 'Market scan'}</b><time>${time(state.at)}</time></span>
      <small>${checked.length}/${frames.length * coins().length} ${selected ? 'pairs' : 'feeds'} checked · ${evaluated * agents.length} entry checks</small>
      <small>${recent.length ? recent.length + (recent.length === 1 ? ' new event' : ' new events') : evaluated ? 'No new signals or exits' : checked.length ? 'Waiting for the next candle' : 'No usable pairs'}</small></span></div>`;
  }
  const html = list
    .slice(0, 120)
    .map((e) => {
      const title = actionLabel(e);
      const detail =
        e.kind === 'buy'
          ? `Entry ${price(e.fill)} · Stop ${price(e.stop)}`
          : e.kind === 'sell'
            ? `${price(e.fill)} · ${esc(e.reason)} · ${pnl(e.pnl)}`
            : esc(e.reason);
      const when = date(e.at) === date(state.at) ? time(e.at) : stamp(e.at);
      const current = focused && ['at', 's', 'f', 'kind', 'agent'].every((k) => focused[k] === e[k]);
      return `<button class="event${current ? ' current' : ''}${e.at === state.at ? ' latest' : ''}" data-event="${events.indexOf(e)}" ${focusPair(e.f, e.s)} title="View ${esc(e.s)}/USDT · ${esc(e.f)}">
      <span class="event-icon ${e.kind}">${icon(e.kind)}</span><span class="event-body">
      <span class="row"><b>${title} ${esc(e.s)}/USDT</b><time>${when}</time></span>
      <small>${esc(e.f)} · ${cap(e.agent)} · ${detail}</small></span></button>`;
    })
    .join('');
  const top = feed.scrollTop;
  feed.innerHTML = summary + (html || empty('No matching trades or signals yet.'));
  feed.scrollTop = top;
}

function renderPerformance() {
  const a = book(),
    closed = a.closed,
    open = Object.values(a.pos),
    news = state.news || {};
  const values = a.curve.map((point) => point[1]),
    lo = Math.min(...values, 9999.99),
    hi = Math.max(...values, 10000.01);
  const points = values
    .map((v, i) => `${(i * 800) / Math.max(1, values.length - 1)},${130 - (120 * (v - lo)) / (hi - lo)}`)
    .join(' ');
  const winRate = closed.length
    ? ((100 * closed.filter((p) => p.pnl > 0).length) / closed.length).toFixed(1) + '%'
    : '—';
  const stats = agents.map((agent) => {
    const done = closed.filter((p) => p.agent === agent);
    return row(
      cap(agent),
      open.filter((p) => p.agent === agent).length,
      done.length,
      pnl(done.reduce((sum, p) => sum + p.pnl, 0)),
    );
  });
  const exits = closed
    .slice(-20)
    .reverse()
    .map((p) =>
      row(
        stamp(p.exit_time),
        pairButton(frame, p.symbol),
        cap(p.agent) + (p.side === -1 ? ' · Short' : ' · Long'),
        esc(p.exit_reason),
        pnl(p.pnl),
      ),
    );
  const signals = a.signals
    .slice(-20)
    .reverse()
    .map(([t, s, agent, reason, side]) =>
      row(
        stamp(t),
        pairButton(frame, s),
        cap(agent) + (side === -1 ? ' · Short' : ' · Long'),
        esc(reason),
      ),
    );
  $('performance').innerHTML = `
    <div class="performance-grid">
      <article><div class="row"><h2>${esc(frame)} net equity</h2><small>Started at $10,000</small></div>
        <div class="nav-value">${money(a.nav)}</div>
        <svg class="curve" role="img" aria-label="Paper equity history" viewBox="0 0 800 140" preserveAspectRatio="none">
          <path d="M0 10H800 M0 70H800 M0 130H800" stroke="var(--line)"/>
          <polyline fill="none" stroke="var(--mint)" stroke-width="2" points="${points}"/></svg>
        <div class="row"><span>Today ${pnl(a.nav - a.base)}</span><span>Drawdown ${((1 - a.nav / a.peak) * 100).toFixed(2)}%</span><span>Win rate ${winRate}</span></div>
        <progress max="${state.end - state.start}" value="${Math.max(0, Math.min(state.at, state.end) - state.start)}" aria-label="Seven-day trial progress"></progress>
      </article>
      <article><h2>Strategy performance</h2>${table('Bot|Open|Closed|Realized', stats, '')}
        <p>Risk manager · ${esc(risk(a) || 'Monitoring')}<br>Telegram · ${esc(state.telegram)}</p>
        <p>Last check · ${stamp(state.at)}</p></article>
    </div>
    <article>${positions(false)}</article>
    <div class="performance-grid">
      <div style="min-width:0">
        <article><h2>Latest exits</h2>${table('Time|Pair|Bot|Reason|Net', exits, 'No exits yet.')}</article>
        <article><h2>Signal decisions</h2>${table('Time|Pair|Bot|Decision', signals, 'No signals yet.')}</article>
      </div>
      <article><h2>News watch</h2><p>Keyword score · ${esc(news.score ?? 'Unavailable')} · ${news.n || 0} headlines</p>
        <small>${news.at ? stamp(news.at) : ''} · ${esc(state.news_error || 'Google News')}</small>
        ${(news.events || []).map(([t, title]) => `<p class="warn">${esc(title)} · ${stamp(t)}</p>`).join('')}
        ${(news.headlines || []).map((title) => `<p>${esc(title)}</p>`).join('')}</article>
    </div>`;
}

// Sliding tab indicator, measured from the actual labels so it follows text zoom.
function updateTabs() {
  const marker = $('nav-indicator');
  document.querySelectorAll('nav [data-view]').forEach((button) => {
    const active = button.dataset.view === view;
    button.setAttribute('aria-pressed', active);
    if (!active) return;
    marker.classList.toggle('sliding', Boolean(marker.dataset.view) && marker.dataset.view !== view);
    marker.style.width = button.offsetWidth + 'px';
    marker.style.left = button.offsetLeft + 'px';
    if (marker.dataset.view !== view) {
      marker.dataset.view = view;
      const nav = button.parentElement;
      nav.scrollLeft = button.offsetLeft - (nav.clientWidth - button.offsetWidth) / 2;
    }
  });
}
const navResize = new ResizeObserver(updateTabs);
document.querySelectorAll('nav [data-view]').forEach((b) => navResize.observe(b));
function render() {
  updateTabs();
  $('world').hidden = view !== 'world';
  $('analysis').hidden = view !== 'analysis';
  $('flow').hidden = view !== 'flow';
  $('intelligence').hidden = view !== 'intelligence';
  $('scorecard').hidden = view !== 'scorecard';
  $('frames').hidden = isWorldView() || combinedView();
  if (view !== 'flow') window.flowUI?.stop();
  $('monitor').hidden = view !== 'monitor';
  $('performance').hidden = view !== 'performance';
  if (view === 'scorecard') {
    $('scorecard').innerHTML = window.scorecard.draw(
      { row, table, pnl, esc, stamp, now }, state, window.worldUI.snapshot().data, window.riskSnapshot,
    );
    return renderHealth();
  }
  if (view === 'intelligence') {
    intelligence.draw(state, window.worldUI.snapshot().data);
    return renderHealth();
  }
  if (isWorldView()) return window.worldUI.draw();
  $('costs').textContent =
    'Simulated fills · 0.10% fee + 0.05% slippage per side · ' +
    (state?.books[frame]?.sizing ? 'Adaptive sizing · See Scorecard' : '5% crypto cap') + ' · Local time';
  if (!state) return renderHealth();
  renderFrames();
  if (view === 'monitor') {
    renderMarket();
    renderFeed();
    $('positions').innerHTML = positions(true);
    renderScanner();
  } else renderPerformance();
  $('deadline').textContent = `Seven-day trial · ${state.done ? 'Ended' : 'Ends'} ${stamp(state.end)}`;
  renderHealth();
}
document.addEventListener('click', (e) => {
  const button = e.target.closest('button');
  if (button?.dataset.watchMarket) {
    const { watchMarket, interval } = button.dataset;
    if (!window.worldUI?.focusInstrument(watchMarket, interval)) return;
    view = 'world';
    document.title = 'Four Finger · Markets';
    render();
    window.scrollTo?.({ top: 0 });
    return;
  }
  if (!button || (!state && !button.dataset.view)) return;
  const data = button.dataset;
  if (data.filter) {
    filter = data.filter;
    document
      .querySelectorAll('[data-filter]')
      .forEach((b) => b.setAttribute('aria-pressed', b.dataset.filter === filter));
    $('feed').scrollTop = 0;
    followEvent();
    render();
  } else if (data.frame || data.view) {
    if (data.frame) {
      setFollowing(false);
      frame = data.frame;
      focused = events[data.event] || null;
    }
    if (data.view) {
      view = data.view;
      document.title = 'Four Finger · ' + (data.view === 'analysis' ? 'Analysis' : button.textContent);
      window.scrollTo?.({ top: 0 });
      refresh();
      followEvent();
    }
    if (data.pair) {
      symbol = data.pair;
      view = 'monitor';
      document.title = 'Four Finger · Crypto bots';
    }
    render();
    if (data.pair) {
      const plot = $('chart').getBoundingClientRect();
      if (plot.top < 65 || plot.bottom > window.innerHeight)
        $('frames').scrollIntoView({ block: 'start' });
    }
  }
});
$('pair').onchange = (e) => {
  setFollowing(false);
  focused = null;
  symbol = e.target.value;
  render();
};
$('scope').onchange = () => {
  $('feed').scrollTop = 0;
  followEvent();
  render();
};
$('follow').onclick = () => {
  setFollowing(!following);
  followEvent();
  render();
};
$('refresh').onclick = refresh;
new ResizeObserver(renderChart).observe($('chart'));
if (window.worldUI) {
  window.worldUI.init(() => {
    if (combinedView()) render();
  });
  render();
}
document.addEventListener('visibilitychange', () => {
  if (!document.hidden) refresh();
});
refresh();
setInterval(refresh, 5000);
setInterval(renderHealth, 1000);
