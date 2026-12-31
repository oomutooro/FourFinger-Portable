'use strict';

const frames = ['M1', 'M5', 'M15', 'M30', 'H1'];
const interval = 300000;
const dataURL =
  'https://raw.githubusercontent.com/oomutooro/FourFinger-Portable/monitor-data/summary.json';
const storageKey = 'FourFinger-Portable:public-summary:v1';

function valid(data) {
  const count = (n) => Number.isSafeInteger(n) && n >= 0;
  const stats = (b) =>
    b && count(b.closed) && count(b.wins) && b.wins <= b.closed && Number.isFinite(b.net);
  const book = (b) =>
    stats(b) &&
    Number.isFinite(b.equity) &&
    count(b.buys) &&
    count(b.sells) &&
    typeof b.halted === 'boolean' &&
    typeof b.paused === 'boolean' &&
    Array.isArray(b.curve) &&
    b.curve.length === b.closed + 1 &&
    b.curve[0] === 0 &&
    b.curve.every(Number.isFinite) &&
    Math.abs(b.curve.at(-1) - b.net) < 0.001;
  const feed = (f) =>
    f &&
    count(f.at) &&
    f.at > 0 &&
    typeof f.done === 'boolean' &&
    count(f.fresh) &&
    count(f.total) &&
    f.fresh <= f.total;
  if (data?.version !== 1 || !count(data.end) || !feed(data.markets) || !feed(data.crypto))
    return false;
  const g = data.markets.gold;
  return Boolean(
    book(data.markets.book) &&
    count(data.markets.checks) &&
    frames.every((k) => book(data.crypto.books?.[k])) &&
    stats(g) &&
    stats(g.long) &&
    stats(g.short) &&
    g.long.closed + g.short.closed === g.closed &&
    count(g.signals) &&
    count(g.blocks) &&
    typeof g.open === 'boolean',
  );
}

function status(data, now, offline) {
  if (data.markets.done && data.crypto.done) return 'Trial complete';
  if (now >= data.end) return 'Final update pending';
  if (offline) return 'Saved report';
  const age = [data.markets, data.crypto].filter((f) => !f.done).map((f) => now - f.at);
  if (age.some((a) => a < -120)) return 'Check device clock';
  if (age.some((a) => a > 720)) return 'Updates delayed';
  return 'Updates current';
}

function newer(a, b) {
  return (
    !b ||
    a.end > b.end ||
    (a.end === b.end &&
      ['markets', 'crypto'].every((key) => a[key].at >= b[key].at && (!b[key].done || a[key].done)))
  );
}

function plot(points) {
  const lo = Math.min(...points);
  const hi = Math.max(...points);
  const y = (n) => (hi === lo ? 47 : 86 - ((n - lo) / (hi - lo)) * 78);
  const path =
    points.length === 1
      ? 'M5 47 L315 47'
      : points
          .map(
            (p, i) =>
              (i ? 'L' : 'M') +
              (5 + (i * 310) / (points.length - 1)).toFixed(2) +
              ' ' +
              y(p).toFixed(2),
          )
          .join(' ');
  return { path, zero: y(0), last: y(points.at(-1)) };
}

function start() {
  const el = (id) => document.getElementById(id);
  const write = (id, value) => {
    el(id).textContent = value;
  };
  const date = (seconds) =>
    new Date(seconds * 1000).toLocaleString('en-GB', {
      timeZone: 'Africa/Kampala',
      day: 'numeric',
      month: 'short',
      hour: '2-digit',
      minute: '2-digit',
    });
  const usd = (n) =>
    n.toLocaleString('en-US', {
      style: 'currency',
      currency: 'USD',
      minimumFractionDigits: n && Math.abs(n) < 0.01 ? 4 : 2,
    });
  const signed = (n) => (n > 0 ? '+' : '') + usd(n);
  const color = (n) => (n > 0 ? 'up' : n < 0 ? 'down' : '');
  function amount(id, n) {
    el(id).className = color(n);
    write(id, signed(n));
  }

  let data,
    install,
    busy = false,
    offline = true;
  let group = 'markets',
    frame = 'M5';
  const tabs = Array.from(document.querySelectorAll('[data-tab]'));
  const picks = Array.from(el('frames').children);
  const rows = frames.map((f) => {
    const button = document.createElement('button');
    button.className = 'row trade';
    button.append(
      document.createElement('span'),
      document.createElement('span'),
      document.createElement('b'),
    );
    button.firstChild.textContent = f;
    el('comparison').append(button);
    return button;
  });
  tabs.forEach((btn) =>
    btn.addEventListener('click', () => {
      group = btn.dataset.tab;
      draw();
    }),
  );
  for (const collection of [picks, rows])
    collection.forEach((btn, i) =>
      btn.addEventListener('click', () => {
        frame = frames[i];
        draw();
        if (collection === rows && innerWidth < 760)
          el('frames').scrollIntoView({ block: 'start' });
      }),
    );

  function message() {
    const now = Date.now() / 1000;
    const state = data ? status(data, now, offline) : busy ? 'Connecting…' : 'No report';
    write('state', state);
    el('state').className =
      state === 'Updates current' ? 'good' : state === 'Trial complete' ? 'done' : '';
    let warning = '';
    if (!data && !busy)
      warning = 'Could not load the public summary. Check your connection and tap refresh.';
    else if (data && offline)
      warning =
        'Showing a saved report. Check the scanner times below before relying on these figures.';
    else if (state === 'Updates delayed')
      warning = 'A scanner is over 12 minutes behind. The PC or publisher may be offline.';
    else if (state === 'Final update pending')
      warning = 'The trial deadline has passed. One or both final reports are still missing.';
    else if (state === 'Check device clock') warning = 'The scanner time is ahead of this device.';
    write('warning', warning);
    el('warning').hidden = !warning;
    if (!data) return;
    for (const [name, feed] of [
      ['market', data.markets],
      ['crypto', data.crypto],
    ]) {
      write(name + 'Time', date(feed.at) + (feed.done ? ' · Final' : ''));
      el(name + 'Time').className = !feed.done && now - feed.at > 720 ? 'late' : '';
      write(
        name + 'Feeds',
        feed.done ? 'Scanner finished' : feed.fresh + ' / ' + feed.total + ' fresh feeds',
      );
    }
  }

  function draw() {
    message();
    if (!data) return;
    el('dashboard').hidden = false;
    const markets = group === 'markets';
    tabs.forEach((btn) => btn.setAttribute('aria-pressed', String(btn.dataset.tab === group)));
    el('frames').hidden = el('accounts').hidden = markets;
    el('gold').hidden = !markets;
    const feed = data[group];
    const b = markets ? feed.book : feed.books[frame];
    const gate = feed.done
      ? 'Finished'
      : b.halted
        ? 'Halted'
        : b.paused
          ? 'Paused'
          : 'Paper account';
    write('gate', gate);
    write('title', markets ? 'Markets equity' : 'Crypto · ' + frame + ' equity');
    write('equity', usd(b.equity));
    amount('change', +(b.equity - 10000).toFixed(4));
    amount('net', b.net);
    write('open', b.buys + b.sells);
    write('closed', b.closed);
    write('rate', b.closed ? ((b.wins * 100) / b.closed).toFixed(1) + '%' : '—');
    write('buys', b.buys + (b.buys === 1 ? ' buy' : ' buys'));
    write('sells', b.sells + (b.sells === 1 ? ' sell' : ' sells'));
    const line = plot(b.curve);
    el('line').setAttribute('d', line.path);
    el('baseline').setAttribute('d', 'M5 ' + line.zero + 'H315');
    el('tip').setAttribute('cy', line.last);
    el('fill').setAttribute('d', line.path + ' L315 94 L5 94 Z');
    el('chart').setAttribute(
      'aria-label',
      'Cumulative closed profit from zero to ' + usd(b.net) + ' over ' + b.closed + ' exits',
    );
    write('last', b.closed ? 'Exit ' + b.closed : 'No exits yet');
    const g = data.markets.gold;
    amount('goldPnl', g.net);
    write('goldStatus', g.open ? 'Position open' : 'No open position');
    for (const side of ['long', 'short']) {
      write(side + 'Count', g[side].wins + ' wins / ' + g[side].closed + ' closed');
      amount(side + 'Net', g[side].net);
    }
    write('ema', 'Gold EMA · ' + g.signals + ' signals · ' + g.blocks + ' blocked');
    rows.forEach((btn, i) => {
      const account = data.crypto.books[frames[i]];
      const selected = String(frame === frames[i]);
      btn.setAttribute('aria-pressed', selected);
      picks[i].setAttribute('aria-pressed', selected);
      btn.children[1].textContent = account.closed + ' closed';
      btn.lastChild.className = color(account.net);
      btn.lastChild.textContent = signed(account.net);
    });
    write('checks', data.markets.checks.toLocaleString('en-US') + ' Markets checks since launch');
    write('end', 'Trial deadline · ' + date(data.end) + ' EAT');
  }

  async function refresh() {
    if (busy) return;
    busy = true;
    el('refresh').disabled = true;
    message();
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), 15000);
    try {
      const response = await fetch(dataURL + '?v=' + Math.floor(Date.now() / interval), {
        cache: 'no-store',
        credentials: 'omit',
        referrerPolicy: 'no-referrer',
        signal: controller.signal,
      });
      if (!response.ok) throw Error('Summary unavailable');
      const next = await response.json();
      if (!valid(next) || !newer(next, data)) throw Error('Invalid or old report');
      data = next;
      offline = false;
      try {
        localStorage.setItem(storageKey, JSON.stringify(data));
      } catch {
        /* Private mode */
      }
    } catch {
      offline = true;
    } finally {
      clearTimeout(timer);
      busy = false;
      el('refresh').disabled = false;
      draw();
    }
  }
  try {
    const saved = JSON.parse(localStorage.getItem(storageKey));
    if (valid(saved)) {
      data = saved;
      draw();
    }
  } catch {
    /* First visit or storage disabled */
  }
  el('refresh').addEventListener('click', refresh);
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden) refresh();
  });
  window.addEventListener('online', refresh);
  window.addEventListener('offline', () => {
    offline = true;
    message();
  });
  setInterval(() => {
    if (!document.hidden) refresh();
  }, interval);
  setInterval(message, 30000);
  window.addEventListener('beforeinstallprompt', (event) => {
    event.preventDefault();
    install = event;
    el('install').hidden = false;
  });
  el('install').addEventListener('click', async () => {
    if (install) await install.prompt();
    el('install').hidden = true;
    install = null;
  });
  window.addEventListener('appinstalled', () => {
    el('install').hidden = true;
  });
  if ('serviceWorker' in navigator) navigator.serviceWorker.register('./sw.js').catch(() => {});
  refresh();
}

if (typeof module !== 'undefined') module.exports = { valid, status, newer, plot };
else start();
