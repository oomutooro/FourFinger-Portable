'use strict';

window.analysisUI = (() => {
  const periods = { M5: 5, M15: 15, M30: 30, H1: 60, H4: 240, D1: 1440 };
  const labels = { M5: '5m', M15: '15m', M30: '30m', H1: '1h', H4: '4h', D1: '1d' };
  let snapshot, symbol, frame, shortFrame, priceFor, titleFor, change, lastStudy;
  let bars = window.innerWidth < 600 ? 40 : 64;
  const on = (id) => $(id).getAttribute('aria-pressed') === 'true';
  const active = () => snapshot.assets[symbol];
  const series = (f) => active().bars[f] || snapshot.context?.charts?.[symbol]?.[f];
  const fmt = (x) => priceFor(symbol, x);
  function headlines() {
    const topic = symbol === 'XAUUSD' ? 'Gold' : active().group;
    const feed = snapshot.context?.news?.[topic];
    const name = topic === 'Stock CFDs' ? 'US stock' : topic;
    const matches = active().exness || [];
    const stories = [...matches, ...(feed?.items || [])].filter(
      (item) =>
        now() - item.at < 3 * 86400 &&
        item.at <= now() &&
        /^https:\/\/news\.google\.com\/rss\/articles\//.test(item.url),
    );
    $('headlines').innerHTML =
      `<div class="row subhead"><h2>${esc(name)} news</h2><small>${feed ? 'Checked ' + stamp(feed.at) : 'Google News'}</small></div>
      <p class="detail">Exness · ${esc(symbol)} · ${matches.length ? matches.length + ' public headline matches' : 'No verified public matches'} · Context only</p>
      <div class="news-cards">${
        stories
          .slice(0, 6)
          .map(
            (h) => `<a href="${esc(h.url)}" target="_blank" rel="noopener noreferrer">
        <small>${esc(h.source || 'Google News')} · ${stamp(h.at)}</small>
        <strong>${esc(h.title)}</strong><span>Read article ↗</span></a>`,
          )
          .join('') || empty('No recent headlines available.')
      }</div>`;
  }
  function signals(t) {
    const { close, fast, slow, adx, rsi, hist, macd, signal, percentB, levels, atr, bias } = t;
    const relative = (avg) => (close === avg ? 'at' : close > avg ? 'above' : 'below');
    const strength = adx >= 25 ? 'Strong' : adx < 20 ? 'Weak' : 'Developing';
    const tone = bias === 'Bullish' ? 'positive' : bias === 'Bearish' ? 'negative' : 'neutral';
    const direction = hist > 0 ? 'above' : hist < 0 ? 'below' : 'at';
    const offset = (level) => (atr ? Math.abs(close - level.value) / atr : null);
    const closest = [levels.support[0], levels.resistance[0]]
      .filter(Boolean)
      .sort((a, b) => Math.abs(a.value - close) - Math.abs(b.value - close))[0];
    $('outlook').innerHTML =
      `<div class="bias ${tone}"><div class="row"><h2>${bias}</h2><small>${t.up} bullish · ${t.down} bearish</small></div>
      <p>The last close of ${fmt(close)} was ${relative(fast.at(-1))} the 20-bar average and ${relative(slow.at(-1))} the 50-bar average. MACD is ${direction} its signal line.</p></div>`;
    const factors = [
      [
        `${strength} trend`,
        `ADX is ${adx.toFixed(1)}. ${adx < 20 ? 'Directional movement is weak.' : adx < 25 ? 'Trend strength is between 20 and 25.' : 'Directional movement is pronounced.'}`,
      ],
      [
        t.pattern,
        closest
          ? `Nearest ${closest.name[0] === 'S' ? 'support' : 'resistance'} at ${fmt(closest.value)}${atr ? ' · ' + offset(closest).toFixed(2) + ' ATR from the close' : ''}.`
          : 'No confirmed nearby swing levels.',
      ],
      [
        rsi >= 70
          ? 'RSI above the upper threshold'
          : rsi <= 30
            ? 'RSI below the lower threshold'
            : 'Momentum',
        `RSI is ${rsi.toFixed(1)}. ${rsi >= 70 || rsi <= 30 ? 'An extreme reading alone does not establish a reversal.' : t.up && t.down ? 'Directional signals disagree.' : 'The reading is between 30 and 70.'}`,
      ],
    ];
    $('drivers').innerHTML =
      `<h3>What to watch</h3>${factors.map(([name, detail]) => `<div class="factor"><b>${name}</b><p>${detail}</p></div>`).join('')}`;
    const fixed = (v) => v.toFixed(close < 10 ? 6 : 3);
    const signed = (v, nameP, nameN) =>
      `<span class="${v > 0 ? 'up' : v < 0 ? 'down' : 'muted'}">${v > 0 ? nameP : v < 0 ? nameN : 'Neutral'}</span>`;
    $('measures').innerHTML =
      '<h3>Technical indicators</h3>' +
      table(
        'Indicator|Value|Reading',
        [
          row(
            'RSI (14)',
            rsi.toFixed(2),
            signed(rsi > 55 ? 1 : rsi < 45 ? -1 : 0, 'Above 55', 'Below 45'),
          ),
          row('MACD (12, 26)', fixed(macd), signed(hist, 'Above signal', 'Below signal')),
          row('Signal (9)', fixed(signal), '—'),
          row('SMA 20', fmt(fast.at(-1)), signed(close - fast.at(-1), 'Price above', 'Price below')),
          row('SMA 50', fmt(slow.at(-1)), signed(close - slow.at(-1), 'Price above', 'Price below')),
          row(
            'Bollinger %B',
            percentB == null ? '—' : percentB.toFixed(1) + '%',
            percentB == null
              ? 'Flat'
              : percentB > 100
                ? 'Above band'
                : percentB < 0
                  ? 'Below band'
                  : 'Inside bands',
          ),
          row('ADX (14)', adx.toFixed(2), strength),
          row('ATR (14)', fixed(atr), 'Price units'),
        ],
        '',
      );
    $('evidence').innerHTML =
      t.evidence
        .map(([side, name]) => `<p class="row">${name}${signed(side, 'Bullish', 'Bearish')}</p>`)
        .join('') +
      `<p>Four rules vote on direction. A lead of at least two votes sets the label. This describes the last closed candle and never authorizes a trade.</p>
       <p>Support and resistance use swing lows and highs confirmed by two candles on either side. Nearby pivots within 0.4 ATR are grouped. ADX describes strength independently of direction.</p>`;
  }
  function plot() {
    if (view !== 'analysis' || !lastStudy) return;
    const { result, bar } = lastStudy,
      lines = [];
    if (on('show-fast')) lines.push({ points: result.fast, name: 'SMA 20', color: '#51d4f3' });
    if (on('show-slow')) lines.push({ points: result.slow, name: 'SMA 50', color: '#f4b866' });
    const levels = on('show-levels') ? [...result.levels.support, ...result.levels.resistance] : [];
    const area = $('study-chart');
    const visible = bars;
    drawCandles(
      area,
      { candles: bar.candles, mark: result.close },
      symbol,
      frame,
      periods[frame] * 60,
      snapshot.book.events,
      snapshot.book.pos?.[symbol],
      true,
      fmt,
      { lines, levels, bars: visible },
    );
    $('levels').hidden = !on('show-levels');
    $('levels').innerHTML = ['support', 'resistance']
      .map(
        (key, i) => `<div class="inline">
      <b class="${i ? 'down' : 'up'}">${i ? 'Resistance' : 'Support'}</b>
      ${result.levels[key].map((l) => `<span title="${l.touches} confirmed pivots">${l.name} <b>${fmt(l.value)}</b></span>`).join('') || '<small>No confirmed level</small>'}</div>`,
      )
      .join('');
    $('zoom-in').disabled = bars === 24;
    $('zoom-out').disabled = bars === 96;
  }
  function update() {
    if (!snapshot) return;
    const q = active(),
      bar = series(frame);
    const result = bar && window.technicals.analyze(bar.candles);
    lastStudy = result ? { result, bar } : null;
    $('study-symbol').value = symbol;
    const quote =
      q.status === 'Fresh' && now() - q.ts <= 150 ? 'Mid' : q.status === 'Fresh' ? 'Saved' : q.status;
    $('study-last').innerHTML =
      `<b>${fmt(q.mark)}</b> <small>${esc(quote)} ${q.ts ? time(q.ts) : ''}</small>`;
    $('timeframes').innerHTML = Object.keys(periods)
      .map(
        (f) =>
          `<button data-period="${f}" aria-pressed="${frame === f}" title="${periods[f]} minutes${!series(f) ? ' · Unavailable' : ''}">${labels[f]}${series(f) ? '' : ' ·'}</button>`,
      )
      .join('');
    $('study-label').textContent = `${symbol} · ${labels[frame]}`;
    const contextOnly = !snapshot.frames[frame];
    $('study-update').textContent = bar
      ? `${contextOnly ? 'Analysis only · ' : ''}Closed ${stamp(bar.end)}`
      : 'No completed series';
    headlines();
    if (!result) {
      $('study-chart-blocks').hidden = true;
      $('study-chart-ema').hidden = true;
      $('study-chart-zones').hidden = true;
      $('study-chart-parallel').hidden = true;
      $('study-caption').textContent = '';
      $('show-fast').textContent = 'SMA 20';
      $('show-slow').textContent = 'SMA 50';
      $('study-chart').innerHTML = empty(`Waiting for valid ${labels[frame]} candles for ${symbol}.`);
      $('study-chart').onpointermove = $('study-chart').onpointerleave = null;
      $('levels').innerHTML = '';
      $('outlook').innerHTML = empty(
        'No setup calculated for this interval. Choose an available period or re-analyze after the next scan.',
      );
      for (const id of ['drivers', 'measures', 'evidence']) $(id).innerHTML = '';
      return;
    }
    const [, o, h, l, c] = bar.candles.at(-1),
      prior = bar.candles.at(-2)[4];
    const old =
      now() - bar.end >= periods[frame] * 60 || now() - snapshot.book.at > 150 || snapshot.book.done;
    $('study-caption').innerHTML =
      `<span class="inline"><span>O ${fmt(o)}</span><span>H ${fmt(h)}</span><span>L ${fmt(l)}</span><span>C ${fmt(c)}</span></span>${pct(100 * (c / prior - 1))}`;
    $('show-fast').textContent = 'SMA 20  ' + fmt(result.fast.at(-1));
    $('show-slow').textContent = 'SMA 50  ' + fmt(result.slow.at(-1));
    signals(result);
    if (old)
      $('outlook').insertAdjacentHTML(
        'afterbegin',
        '<p class="warn">Historical reading · latest available close</p>',
      );
    plot();
  }
  function draw(data, s, f, label, format) {
    snapshot = data;
    titleFor = label;
    priceFor = format;
    if (symbol !== s || shortFrame !== f) frame = f;
    symbol = s;
    shortFrame = f;
    if (!$('study-symbol').options.length)
      $('study-symbol').replaceChildren(
        ...Object.keys(data.assets).map((k) => new Option(titleFor(k), k)),
      );
    update();
  }
  function init(select, refresh) {
    change = select;
    $('study-symbol').onchange = (e) => {
      symbol = e.target.value;
      change(symbol, shortFrame);
      update();
    };
    $('timeframes').addEventListener('click', (e) => {
      const f = e.target.closest('button')?.dataset.period;
      if (!f) return;
      frame = f;
      if (snapshot.frames[f]) shortFrame = f;
      change(symbol, shortFrame);
      update();
    });
    $('reanalyze').onclick = () => {
      refresh();
      update();
      if (snapshot)
        $('study-update').textContent =
          'Recalculated ' + time(now()) + ' · ' + $('study-update').textContent;
    };
    for (const k of ['show-fast', 'show-slow', 'show-levels', 'expand']) {
      $(k).onclick = () => {
        $(k).setAttribute('aria-pressed', String(!on(k)));
        if (k === 'expand') {
          $('analysis').classList.toggle('expanded', on(k));
          $(k).textContent = on(k) ? 'Restore' : 'Expand';
        }
        plot();
      };
    }
    $('zoom-in').onclick = () => {
      bars = bars > 64 ? 64 : bars > 40 ? 40 : 24;
      plot();
    };
    $('zoom-out').onclick = () => {
      bars = bars < 40 ? 40 : bars < 64 ? 64 : 96;
      plot();
    };
    new ResizeObserver(plot).observe($('study-chart'));
  }
  return { init, draw };
})();
