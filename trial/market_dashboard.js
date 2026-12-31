'use strict';

// The markets scanner reads a separate local paper account.
window.worldUI = (() => {
  let data,
    onSnapshot,
    loading = false,
    error = '',
    chosen = 'XAUUSD',
    interval = 'M5',
    group = 'All',
    kind = 'all',
    follow = false;
  function matchingEvents() {
    return data.book.events.filter(
      (e) => kind === 'all' || (kind === 'trades' ? e.kind !== 'skip' : e.kind === kind),
    );
  }
  function setFollow(enabled) {
    follow = enabled;
    $('follow-markets').setAttribute('aria-checked', String(enabled));
  }
  function focusLatest(since = 0) {
    if (!follow || !data || view !== 'world') return;
    const latest = matchingEvents().at(-1);
    if (latest && latest.at > since) {
      chosen = latest.s;
      interval = latest.f;
      if (group !== 'All' && group !== current().group) group = 'All';
      $('decisions').scrollTop = 0;
    }
  }
  const names = { XAUUSD: 'Gold', XAGUSD: 'Silver', XPTUSD: 'Platinum', XPDUSD: 'Palladium' };
  const label = (s) =>
    names[s] ? `${names[s]} · ${s}` : s.length === 6 ? `${s.slice(0, 3)}/${s.slice(3)}` : s;
  const fmt = (s, x) =>
    !Number.isFinite(x)
      ? '—'
      : x.toLocaleString('en-US', {
          minimumFractionDigits: 2,
          maximumFractionDigits: s.length === 6 && !names[s] ? 6 : 3,
        });
  const link = (s, f = interval) =>
    `<button data-instrument="${esc(s)}" data-interval="${esc(f)}">${esc(label(s))}</button>`;
  const current = () => data.assets[chosen];
  const isFresh = (q) => q.status === 'Fresh';
  const tag = (q) => (isFresh(q) && q.session ? 'US session closed' : q.status);
  const statusColor = (q) =>
    !isFresh(q) ? (q.status === 'Closed' ? 'muted' : 'warn') : q.session ? 'muted' : 'up';
  const barError = (q, f) => q.errors[f] || (!isFresh(q) ? q.status : 'Awaiting candles');
  const count = (flags) => flags.filter(Boolean).length;
  const shortCriteria = {
    Pullback: ['EMA 20 below EMA 50', 'Close crossed below EMA 20', 'EMA 50 falling over 5 bars'],
    MACD: ['MACD crossed below signal', 'MACD below zero', 'Close below EMA 50'],
    'Range reversal': ['Stochastic fell below 80', 'Close above range midpoint', 'Small EMA gap vs ATR'],
    Squeeze: [
      'Prior volatility in bottom quartile',
      'Close below prior lower band',
      'Band width expanding',
    ],
  };
  const score = (flags) =>
    `<span class="${count(flags) === 3 ? 'up' : count(flags) === 2 ? 'blue' : 'muted'}">${count(flags)}/3</span>`;
  function health() {
    if (!isWorldView()) return;
    let alert = error,
      status = 'Loading markets…',
      color = 'muted';
    if (data) {
      const b = data.book,
        age = now() - b.at;
      if (error) {
        status = 'Offline';
        color = 'down';
      } else if (b.done || now() >= b.end) {
        status = 'Trial ended';
        alert = 'Showing saved paper results. The original trial deadline applies to all portfolios.';
      } else if (age > 150 || age < -5) {
        status = 'Stale';
        color = 'down';
        alert = 'No current scanner update. All prices and signals below are from the last checkpoint.';
      } else if (!Object.values(data.assets).some(isFresh)) {
        status = 'No fresh quotes';
        color = 'warn';
        alert =
          'No usable quotes this scan. Markets may be closed or data may be unavailable. Entries are on hold.';
      } else {
        status = 'Scanning';
        color = 'up';
      }
      $('age').textContent = age >= 0 && age < 120 ? `Updated ${age}s ago` : stamp(b.at);
    } else {
      $('age').textContent = '';
      if (alert) status = 'Waiting for scanner';
    }
    const html = `<b class="${color}">${status}</b>`;
    if ($('health').innerHTML !== html) $('health').innerHTML = html;
    $('warning').hidden = !alert;
    $('warning').textContent = alert;
  }
  function refresh() {
    if (loading) return;
    loading = true;
    $('refresh').classList.add('busy');
    const script = document.createElement('script');
    window.markets = null;
    script.onload = script.onerror = () => {
      script.remove();
      loading = false;
      $('refresh').classList.remove('busy');
      const result = window.markets;
      if (!result?.assets?.XAUUSD || !result.book?.at) {
        error = 'Waiting for markets.js from the paper worker. Retrying every five seconds.';
        onSnapshot?.();
        health();
        return;
      }
      error = '';
      if (data?.book.at === result.book.at && data.book.done === result.book.done) return health();
      const last = data?.book.at || 0;
      data = result;
      // Earlier short entries are sells without realized P&L. Normalize the
      // dashboard copy so entry/exit and direction remain separate.
      if (result.book.events.some((e) => e.kind !== 'skip')) {
        const closed = new Map(result.book.closed.map((p) => [p.symbol + '/' + p.exit_time, p]));
        const events = result.book.events.map((e) => {
          if (e.kind === 'skip') return e;
          const exit = Number.isFinite(e.pnl) || e.action === 'exit';
          const side = e.side ?? (exit ? closed.get(e.s + '/' + e.at)?.side : 1) ?? 1;
          return { ...e, side, kind: exit ? 'sell' : 'buy' };
        });
        data = { ...result, book: { ...result.book, events } };
      }
      // Start on a working gold interval if a provider request failed during launch.
      if (!last && !current().bars[interval]) interval = Object.keys(current().bars)[0] || interval;
      focusLatest(last);
      if (isWorldView()) draw();
      onSnapshot?.();
    };
    script.src = 'markets.js?at=' + Date.now();
    document.head.appendChild(script);
  }
  function chart() {
    if (!data || view !== 'world') return;
    const q = current(),
      series = q.bars[interval],
      plot = $('world-chart');
    if (!series) {
      $('world-chart-blocks').hidden = true;
      $('world-chart-ema').hidden = true;
      $('world-chart-zones').hidden = true;
      $('world-chart-parallel').hidden = true;
      const available = Object.keys(q.bars);
      plot.innerHTML = empty(
        `${label(chosen)} · ${barError(q, interval)}. No current ${interval} candles.` +
          (available.length ? ' Available intervals · ' + available.join(', ') : ''),
      );
      plot.onpointermove = plot.onpointerleave = null;
      return;
    }
    drawCandles(
      plot,
      { candles: series.candles, mark: q.mark ?? series.close },
      chosen,
      interval,
      data.frames[interval] * 60,
      data.book.events,
      data.book.pos[chosen],
      true,
      (x) => fmt(chosen, x),
    );
  }
  function market() {
    const q = current(),
      series = q.bars[interval],
      b = data.book;
    if (!$('instrument').options.length) {
      $('instrument').replaceChildren(...Object.keys(data.assets).map((s) => new Option(label(s), s)));
    }
    $('instrument').value = chosen;
    $('instrument-art').innerHTML = names[chosen]
      ? `<svg viewBox="0 0 36 36" fill="none">
          <circle cx="18" cy="18" r="17" fill="currentColor" fill-opacity=".12"/>
          <path d="m14 10-3 7h14l-3-7zm-7 9-3 7h13l-2-7zm14 0-2 7h13l-3-7z" fill="currentColor"/>
          <path d="M14 11h8M7 20h8m6 0h8" stroke="#fff" opacity=".65"/></svg>`
      : icon(q.group === 'Forex' ? 'broadcast' : 'instrument');
    $('instrument-art').setAttribute('data-metal', names[chosen] || '');
    $('intervals').innerHTML = Object.keys(data.frames)
      .map(
        (f) =>
          `<button data-interval="${f}" title="${q.bars[f] ? 'Closed candles available' : esc(barError(q, f))}" aria-pressed="${interval === f}">${f}${q.bars[f] ? '' : ' <span class="warn">·</span>'}</button>`,
      )
      .join('');
    $('market-price').innerHTML =
      `<b>${fmt(chosen, q.mark)}</b>${series && isFresh(q) ? pct(100 * (q.mark / series.close - 1)) : ''}`;
    $('market-label').innerHTML =
      `<span>${esc(q.name || chosen)} · ${esc(q.group)} · <span class="${statusColor(q)}">${esc(tag(q))}</span></span>
      <span>Closed candles</span>`;
    $('market-status').innerHTML = q.ts
      ? `<span>Bid <b>${fmt(chosen, q.bid)}</b></span><span>Ask <b>${fmt(chosen, q.ask)}</b></span>
      <span>Spread <b>${(((q.ask - q.bid) / q.mark) * 10000).toFixed(2)} bp</b></span>
      <span>Quote ${stamp(q.ts)}</span>`
      : 'No quote received';
    const holding = b.pos[chosen];
    if (chosen === 'XAUUSD' && b.goldEMA) {
      const last = b.goldEMA.last;
      const note = last
        ? `${stamp(last.at)} · ${esc(last.frame)} ${last.side === 1 ? 'buy' : 'sell'} · ${esc(last.outcome)}`
        : 'Waiting for a new crossover';
      $('market-status').innerHTML += `<div class="row open-trade"><b>Gold EMA 5/8 · Last cross across all frames</b><span>${note}</span></div>`;
    }
    window.costPreview(
      'market-cost',
      series?.costCheck,
      b.done || now() - b.at > 150 ? 'Saved check' : q.session ? 'Session closed' : '',
      interval,
      series?.shortCost,
    );
    if (holding)
      $('market-status').innerHTML += `<div class="row open-trade">
      <b>${holding.side === -1 ? 'Short' : 'Long'} · ${holding.frame} · ${esc(holding.agent)}</b><span>Entry ${fmt(chosen, holding.entry)}</span>
      <span>Stop ${fmt(chosen, holding.stop)}</span><span>Target ${fmt(chosen, holding.target)}</span>
      <span>${isFresh(q) ? 'Open' : 'Saved'} P&amp;L ${pnl(holding.pnl)}</span></div>`;
    $('checks-at').textContent = series
      ? `${chosen} · ${interval} · Closed ${time(series.end)}`
      : `${interval} · ${barError(q, interval)}`;
    $('world-strategies').innerHTML = Object.entries(data.rules)
      .map(([agent, criteria]) => {
        const flags = series?.checks[agent];
        const shorts = series?.short_checks?.[agent];
        const last =
          series &&
          b.events.findLast(
            (e) => e.s === chosen && e.f === interval && e.agent === agent && e.at >= series.end,
          );
        const position = b.pos[chosen];
        let note = '';
        if (position?.agent === agent && position.frame === interval)
          note = `<small>Holding ${position.side === -1 ? 'short' : 'long'} · ${pnl(position.pnl)}</small>`;
        else if (last) note = `<small>${esc(last.reason)}</small>`;
        if (chosen === 'XAUUSD' && interval === 'M5' && agent === 'Range reversal' && b.goldEMA)
          note += '<small>New M5 entries paused</small>';
        return `<article class="strategy">
        <div class="row"><h3>${esc(agent)}</h3>Long ${flags ? score(flags) : '—'}</div>
        <div class="checks">${criteria.map((c, i) => `<div class="check"><i class="${flags?.[i] ? 'up' : 'muted'}">${!flags ? '–' : flags[i] ? '✓' : '○'}</i>${esc(c)}</div>`).join('')}</div>
        ${shorts ? `<div class="row">Short ${score(shorts)}</div><div class="checks">${shortCriteria[agent].map((c, i) => `<div class="check"><i class="${shorts[i] ? 'up' : 'muted'}">${shorts[i] ? '✓' : '○'}</i>${esc(c)}</div>`).join('')}</div>` : ''}
        ${note}</article>`;
      })
      .join('');
    chart();
  }
  // Every miniature chart uses recorded observations. Omit it if history is unavailable.
  function spark(values, title) {
    if (values.length < 2 || !values.every(Number.isFinite)) return '';
    const low = Math.min(...values), span = Math.max(...values) - low;
    const points = values.map((v, i) =>
      `${(i * 94 / (values.length - 1) + 3).toFixed(1)},${span ? (35 - 31 * (v - low) / span).toFixed(1) : 19}`
    );
    const [x, y] = points.at(-1).split(',');
    return `<svg class="mini" viewBox="0 0 100 44" role="img" aria-label="${title}">
      <title>${title}</title><defs><linearGradient id="equity-fill" x2="0" y2="1">
        <stop stop-color="currentColor" stop-opacity=".3"/><stop offset="1" stop-color="currentColor" stop-opacity="0"/>
      </linearGradient></defs>
      <polygon points="3,44 ${points.join(' ')} 97,44" fill="url(#equity-fill)"/>
      <polyline points="${points.join(' ')}" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linejoin="round"/>
      <circle cx="${x}" cy="${y}" r="2.6" fill="currentColor"/></svg>`;
  }
  function bars(values, title) {
    if (!values.length || !values.every(Number.isFinite)) return '';
    const max = Math.max(0, ...values), min = Math.min(0, ...values);
    const scale = 36 / (max - min || 1), zero = 3 + max * scale;
    const rects = values.map((v, i) =>
      `<rect x="${i * 6}" y="${zero - Math.max(0, v) * scale}" width="4" height="${Math.max(1, Math.abs(v) * scale)}" rx="1.4" fill="${v < 0 ? 'var(--red)' : v ? 'currentColor' : 'var(--line)'}"/>`
    );
    return `<svg class="mini" viewBox="0 0 96 44" role="img" aria-label="${title}"><title>${title}</title>${rects.join('')}</svg>`;
  }
  function activity() {
    const b = data.book,
      assets = Object.values(data.assets),
      fresh = assets.filter(isFresh);
    const closed = assets.filter((q) => q.status === 'Closed').length;
    const usable = fresh.reduce(
      (v, q) => v + Object.values(q.bars).filter((bar) => bar.end <= q.ts).length,
      0,
    );
    const total = assets.length * Object.keys(data.frames).length;
    const both = assets.some((q) => Object.values(q.bars).some((bar) => bar.short_checks));
    const checksPerBar = Object.keys(data.rules).length * (both ? 2 : 1);
    const checks = usable * checksPerBar;
    const scans = b.scans || [];
    const info = (id, name, value, detail, graphic) =>
      `<div class="metric ${id}"><span class="metric-label">${icon(id)}${name}</span>
       <strong>${value}</strong><small>${detail}</small>${graphic}</div>`;
    const percent = Math.round(100 * fresh.length / assets.length);
    $('overview').innerHTML =
      info('wallet', 'Portfolio equity', money(b.nav), '$10,000 starting balance',
        spark(scans.slice(-40).map(s => s.nav), 'Equity over recent scans')) +
      info('returns', 'Net P&L', pnl(b.nav - 10000),
        `${Object.keys(b.pos).length} open · ${b.closed.length} closed`,
        bars(b.closed.slice(-16).map(p => p.pnl), 'Net results of recent exits')) +
      info('broadcast', 'Fresh quotes', `${fresh.length} / ${assets.length}`,
        `${closed} closed · ${assets.length - closed - fresh.length} unavailable`,
        `<svg class="gauge" viewBox="0 0 56 56" role="img" aria-label="${percent}% fresh">
         <circle cx="28" cy="28" r="23" stroke="var(--line)"/>
         <circle cx="28" cy="28" r="23" pathLength="100" stroke-dasharray="${percent} 100" stroke-linecap="round" stroke="currentColor" transform="rotate(-90 28 28)"/>
         <text x="28" y="32" text-anchor="middle">${percent}%</text></svg>`) +
      info('scan', 'Current checks', `${checks} / ${total * checksPerBar}`,
        `<span title="From ${stamp(b.start)}">${b.checks.toLocaleString('en-US')} since launch</span>`,
        bars(scans.slice(-16).map(s => s.checks), 'New checks per recent scan'));
    const gate = b.done ? 'Finished' : b.halt ? 'Drawdown halt' : b.pause ? 'Daily pause' : 'Active';
    const expanded = $('coverage').querySelector('details')?.open;
    $('coverage').innerHTML =
      `<div class="row"><b>Latest scan · ${time(b.at)}</b><span class="pill ${gate === 'Active' ? 'good' : 'block'}">${gate}</span></div>
      <p>${data.newChecks} new checks · ${usable} symbol &amp; timeframe pairs</p>
      <details ${expanded ? 'open' : ''}><summary>${fresh.filter((q) => q.session).length} quotes outside US hours</summary>
      <p>Entries use closed candles. Each scan checks longs against fresh bids and shorts against fresh asks.</p></details>`;
    const items = matchingEvents().slice(-100).reverse();
    const feed = $('decisions'),
      offset = feed.scrollTop;
    const eventsHTML = items
      .map(
        (e) => `<button class="event" data-instrument="${esc(e.s)}" data-interval="${esc(e.f)}">
      <span class="event-icon ${e.kind}">${icon(e.kind)}</span><span class="event-body"><span class="row">
        <b>${esc(e.s)} <span class="frame-tag">${esc(e.f)}</span></b>
        <span class="decision-label ${e.kind}">${window.tradeLabel(e)}</span>
        <time>${date(e.at) === date(b.at) ? time(e.at) : stamp(e.at)}</time></span>
        <small>${esc(e.agent)} · ${e.fill ? fmt(e.s, e.fill) + ' · ' : ''}${esc(e.reason)} ${e.kind === 'sell' ? pnl(e.pnl) : ''}</small>
      </span></button>`,
      )
      .join('');
    const closeSetups = [];
    for (const [s, q] of Object.entries(data.assets)) {
      if (!isFresh(q) || q.session) continue;
      for (const [f, bar] of Object.entries(q.bars)) {
        if (bar.end > q.ts) continue;
        for (const [agent, flags, short] of [
          ...Object.entries(bar.checks),
          ...Object.entries(bar.short_checks || {}).map(([a, v]) => [a, v, true]),
        ]) {
          if (count(flags) !== 2) continue;
          closeSetups.push(`<button class="event" data-instrument="${esc(s)}" data-interval="${f}">
            <span class="event-icon">${icon('scan')}</span><span class="event-body"><span class="row"><b>${s} · ${f}</b><span class="blue">2/3</span></span>
            <small>${short ? 'Short' : 'Long'} · ${esc(agent)} · Unmet · ${esc((short ? shortCriteria : data.rules)[agent][flags.indexOf(false)])}</small></span></button>`);
          break;
        }
      }
    }
    feed.innerHTML =
      (eventsHTML || empty('No matching decisions yet.')) +
      (kind === 'all' && closeSetups.length
        ? '<h3>One condition remaining</h3>' + closeSetups.slice(0, 12).join('')
        : '');
    feed.scrollTop = offset;
  }
  function scanner() {
    const assets = Object.entries(data.assets);
    const groups = ['All', ...new Set(assets.map(([, q]) => q.group))];
    $('classes').innerHTML = groups
      .map(
        (k) =>
          `<button data-group="${esc(k)}" aria-pressed="${group === k}">${esc(k)} ${assets.filter(([, q]) => k === 'All' || q.group === k).length}</button>`,
      )
      .join('');
    const rows = [];
    for (const [s, q] of assets) {
      if (group !== 'All' && group !== q.group) continue;
      const bar = q.bars[interval];
      const signals = Object.keys(data.rules).map((name) =>
        bar
          ? bar.short_checks
            ? `L ${score(bar.checks[name])} S ${score(bar.short_checks[name])}`
            : score(bar.checks[name])
          : '—',
      );
      const status = bar
        ? bar.end > q.ts
          ? 'Awaiting quote'
          : time(bar.end)
        : esc(barError(q, interval));
      const cells = [
        link(s),
        esc(q.group),
        fmt(s, q.mark),
        `<span class="${statusColor(q)}">${esc(tag(q))}</span>`,
        ...signals,
        status,
      ];
      rows.push({ cells, selected: s === chosen });
    }
    $('universe').innerHTML =
      table(
        `Instrument|Market|Mid|Quote / session|${Object.keys(data.rules).join('|')}|${interval} close`,
        rows,
        'No symbols.',
      ) +
      '<p class="detail">Each score counts conditions met on the last closed candle. A 3/3 setup still needs a current quote and approval from the risk checks.</p>';
  }
  function results() {
    const b = data.book,
      held = Object.values(b.pos);
    const rows = held.map((p) =>
      row(
        link(p.symbol, p.frame),
        p.frame,
        esc(p.agent) + (p.side === -1 ? ' · Short' : ' · Long'),
        stamp(p.entry_time),
        fmt(p.symbol, p.entry),
        fmt(p.symbol, p.mark),
        fmt(p.symbol, p.stop),
        fmt(p.symbol, p.target),
        money(p.size),
        money(p.sizing?.margin ?? p.size),
        p.plan ? money(p.plan.risk) : '—',
        esc(p.sizing?.tier ?? 'Earlier entry'),
        pnl(p.pnl),
        isFresh(data.assets[p.symbol]) ? 'Fresh' : `Saved ${stamp(p.marked)}`,
      ),
    );
    $('holdings').innerHTML =
      `<div class="row"><h2>Open positions · ${rows.length}</h2><small>${b.sizing
        ? 'Adaptive sizing · ' + money(b.sizing.margin) + ' reserved · ' + money(b.sizing.free) + ' free · See Scorecard for limits'
        : 'Up to 1% per position · 2% per asset class · 5% overall at entry'}</small></div>` +
      table(
        'Instrument|Frame|Strategy|Opened|Entry|Exit quote|Stop|Target|Exposure|Margin|Stop risk|Tier|Net P&L|Mark',
        rows,
        'No open positions in this portfolio.',
      );
    function summary(title, keys, match, strategy) {
      const rows = keys.map((k) => {
        const closed = b.closed.filter((p) => match(p) === k);
        const open = held.filter((p) => match(p) === k);
        const rate = closed.length
          ? Math.round((100 * closed.filter((p) => p.pnl > 0).length) / closed.length) + '%'
          : '—';
        return row(
          esc(k),
          ...(strategy ? [b.counts[k].toLocaleString('en-US')] : []),
          open.length,
          closed.length,
          rate,
          pnl(closed.reduce((total, p) => total + p.pnl, 0)),
        );
      });
      return `<article class="section"><h2>${title}</h2>${table((strategy ? 'Strategy|Checks' : 'Class') + '|Open|Closed|Win rate|Realized', rows, '')}</article>`;
    }
    $('scoreboard').innerHTML =
      summary('Strategy results', Object.keys(data.rules), (p) => p.agent, true) +
      summary(
        'Asset results',
        [...new Set(Object.values(data.assets).map((q) => q.group))],
        (p) => data.assets[p.symbol].group,
        false,
      );
    const history = b.closed
      .slice(-25)
      .reverse()
      .map((p) =>
        row(
          link(p.symbol, p.frame),
          p.frame,
          esc(p.agent) + (p.side === -1 ? ' · Short' : ' · Long'),
          stamp(p.exit_time),
          fmt(p.symbol, p.entry),
          fmt(p.symbol, p.exit),
          esc(p.exit_reason),
          pnl(p.pnl),
        ),
      );
    $('world-history').innerHTML =
      '<h2>Latest exits</h2>' +
      table(
        'Instrument|Frame|Strategy|Time|Entry|Exit|Reason|Realized',
        history,
        'No completed trades yet.',
      ) +
      '<p class="detail">Long and short paper simulation. Buys use the ask and sales use the bid. Sampled quotes can miss moves between scans. Borrowing costs, financing and broker commissions are excluded.</p>';
  }
  function draw() {
    health();
    $('deadline').textContent = data
      ? `Paper trial · ${data.book.done ? 'Ended' : 'Ends'} ${stamp(data.book.end)}`
      : '';
    $('costs').textContent = 'Biquote · Bid/ask spread + 0.01% simulated slippage per side · Local time';
    if (!data) return;
    if (view === 'analysis') return window.analysisUI.draw(data, chosen, interval, label, fmt);
    if (view === 'flow') return window.flowUI.draw(data);
    market();
    activity();
    scanner();
    results();
  }
  function focusInstrument(s, f) {
    if (!data?.assets[s] || !data.frames[f]) return false;
    setFollow(false);
    chosen = s;
    interval = f;
    if (group !== 'All' && group !== current().group) group = 'All';
    return true;
  }
  function select(s, f) {
    if (!focusInstrument(s, f)) return;
    market();
    scanner();
  }
  function init(callback) {
    onSnapshot = callback;
    window.analysisUI?.init((s, f) => {
      setFollow(false);
      chosen = s;
      if (data?.frames[f]) interval = f;
      if (group !== 'All' && current().group !== group) group = 'All';
    }, refresh);
    window.flowUI?.init();
    $('instrument').onchange = (e) => select(e.target.value, interval);
    $('chart-focus').onclick = () => {
      const button = $('chart-focus');
      const wide = button.getAttribute('aria-pressed') !== 'true';
      button.setAttribute('aria-pressed', String(wide));
      button.title = wide ? 'Restore chart' : 'Expand chart';
      button.setAttribute('aria-label', button.title);
      $('world').classList.toggle('expanded', wide);
    };
    $('follow-markets').onclick = () => {
      setFollow(!follow);
      focusLatest();
      draw();
    };
    $('world').addEventListener('click', (e) => {
      const button = e.target.closest('button');
      if (!data || !button) return;
      const d = button.dataset;
      if (d.kind) {
        kind = d.kind;
        document.querySelectorAll('[data-kind]').forEach((tab) =>
          tab.setAttribute('aria-pressed', String(tab.dataset.kind === kind)));
        $('decisions').scrollTop = 0;
        focusLatest();
        draw();
      } else if (d.group) {
        group = d.group;
        scanner();
      } else if (d.interval) {
        select(d.instrument || chosen, d.interval);
        if (d.instrument && $('world-chart').getBoundingClientRect().top < 90)
          $('overview').scrollIntoView({ block: 'start' });
      }
    });
    new ResizeObserver(chart).observe($('world-chart'));
  }
  return { init, refresh, draw, health, focusInstrument, snapshot: () => ({ data, error }) };
})();
