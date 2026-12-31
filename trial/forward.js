'use strict';
window.forwardUI = (() => {
  const rules = {
    momentum: ['EMA momentum', 'Four EMA trend · RSI and MACD'],
    guarded: ['Guarded breakout', 'EMA momentum · 20-bar break and loss cooldown'],
    confirmed: ['Confirmed trend', 'Two timeframes · Choppiness and distance checks'],
    current: ['Original signals', 'Long only · Original exits'],
    trail: ['Original + trail', 'Long only · Trailing stop'],
    cross: ['EMA 5 / 8', 'Both sides · Fast crossover'],
    crossTrail: ['5 / 8 + trail', 'Both sides · Trailing stop'],
    slow: ['EMA 20 / 50', 'Both sides · Slow crossover'],
    stack: ['Four EMA trend', 'Both sides · Break of prior high or low'],
  };
  const side = (s) => (s === 1 ? '<b class="up">Long</b>' : '<b class="down">Short</b>');
  const bias = (s) =>
    s === 1 ? '<b class="up">Bullish</b>' : s === -1 ? '<b class="down">Bearish</b>' : 'Mixed';
  const pct = (net, n) =>
    n
      ? `<b class="${net > 0 ? 'up' : net < 0 ? 'down' : ''}">${net > 0 ? '+' : ''}${(net / n).toFixed(3)}%</b>`
      : '—';
  const number = (n) =>
    Number.isFinite(n) ? n.toLocaleString('en-US', { maximumSignificantDigits: 7 }) : '—';

  function decision(s, rows) {
    const reason = s.waiting || s.decision;
    if (!rows || rows.length < 2) return reason;
    const price = number(rows.at(-1)[4]),
      prior = rows.at(-2);
    if (reason === 'Waiting for prior low break')
      return `Close ${price} ≥ prior low ${number(prior[3])} · Waiting for a lower close`;
    if (reason === 'Waiting for prior high break')
      return `Close ${price} ≤ prior high ${number(prior[2])} · Waiting for a higher close`;
    return reason;
  }

  function sources(catalog, state, markets, api) {
    const all = [],
      headers = [];
    for (const [name, snapshot, primary, crypto] of [
      ['Markets', markets, markets?.book, false],
      ['Crypto', state, state, true],
    ]) {
      const keys = catalog.filter((c) => (c.group === 'Crypto') === crypto);
      if (!keys.length) continue;
      const run = snapshot?.parallel;
      if (
        !run ||
        run.version !== 1 ||
        run.trial !== primary.start ||
        run.end !== primary.end ||
        run.at !== primary.at ||
        !run.series
      ) {
        headers.push(
          `<span class="warn">${name} · ${snapshot?.parallel_error ? 'Study unavailable. Check the worker log.' : 'Waiting for a matching checkpoint'}</span>`,
        );
        continue;
      }
      const stale = api.now() - run.at > 150 || run.at > api.now() + 10 || api.now() >= run.end;
      const status = run.done ? 'Finished' : stale ? 'Stale' : 'Scanning';
      headers.push(
        `<span><b class="${run.done ? '' : stale ? 'warn' : 'up'}">${name} · ${status}</b> · Started ${api.stamp(run.start)} · Saved ${api.stamp(run.at)}</span>`,
      );
      if (run.qualityStart) {
        headers.push(`<span>${name} · Entry studies from ${api.stamp(run.qualityStart)}</span>`);
      }
      if (run.pausedStudies?.crossTrail) {
        headers.push(`<span>${name} · EMA 5/8 + trail entries paused · Existing exits tracked</span>`);
      }
      if (run.reviewStart) {
        headers.push(`<span>${name} · Forecasts from ${api.stamp(run.reviewStart)}</span>`);
      }
      if (run.returnStart) {
        headers.push(`<span>${name} · Pricing from ${api.stamp(run.returnStart)}</span>`);
      }
      for (const { symbol, frame } of keys) {
        const series = run.series[symbol + ':' + frame];
        if (!series || series.symbol !== symbol || series.frame !== frame) continue;
        const asset = markets?.assets[symbol];
        const quote = crypto ? state.monitor?.markets?.[frame]?.[symbol] : asset?.bars[frame];
        const candles = crypto ? quote?.candles.slice(0, -1) : quote?.candles;
        const step = { M5: 300, M15: 900, M30: 1800, H1: 3600 }[frame];
        let waiting = '';
        if (run.done) waiting = 'Study ended';
        else if (stale) waiting = 'Stale checkpoint';
        else if (!crypto && asset?.status !== 'Fresh') waiting = asset?.status || 'Awaiting quote';
        else if (!series.tick || run.at - series.tick > 75) waiting = 'Awaiting quote';
        else if (!candles || !series.end || run.at - series.end >= step) waiting = 'Awaiting candles';
        all.push({ ...series, waiting, crypto, candles });
      }
    }
    return { all, headers };
  }

  function riskPanel(api, all, state, markets) {
    if (!window.quant) return '';
    const { row, pnl, table, stamp } = api;
    const output = [];
    for (const [source, snapshot] of [['markets', markets], ['crypto', state]]) {
      const selected = new Set(all.filter(s => s.crypto === (source === 'crypto'))
        .map(s => s.symbol + ':' + s.frame));
      if (!selected.size) continue;
      const run = snapshot.parallel;
      const saved = window.riskSnapshot?.[source];
      const data = run.riskTape ? run : saved?.trial === run.trial && saved.end === run.end && saved.at <= run.at ? saved : null;
      if (!data) {
        output.push('<p>Waiting for ' + source + ' fills. Reopen Dashboard.cmd to refresh.</p>');
        continue;
      }
      const group = symbol => source === 'crypto' ? 'Crypto' : markets.assets[symbol]?.group;
      try {
        const fills = window.quant.replayRisk(data.riskTape, group, data.at)
          .filter(p => selected.has(p.symbol + ':' + p.frame));
        const rows = [];
        for (const [key, [label]] of Object.entries(rules)) {
          const r = window.quant.riskSummary(fills.filter(p => p.rule === key));
          if (!r) continue;
          const tail = v => v === null ? '—' : pnl(v);
          rows.push(row(label, r.n, r.ready, r.reduced, pnl(r.base.net), pnl(r.shadow.net),
            pnl(r.flat.net), pnl(r.shadow.net - r.flat.net),
            '$' + r.base.drawdown.toFixed(2) + ' → $' + r.shadow.drawdown.toFixed(2),
            tail(r.base.tail) + ' → ' + tail(r.shadow.tail)));
        }
        output.push(`<h4>${source === 'crypto' ? 'Crypto' : 'Markets'} · ${stamp(data.at)}${data !== run ? ' · Saved on dashboard launch' : ''}</h4>` +
          table('Study|Exits|Eligible|Halved|Original|Adaptive|Fixed|Adaptive − fixed|Max drawdown|Worst 5% avg', rows, 'No closed tests here.'));
      } catch {
        output.push('<p>Incomplete ' + source + ' risk data. Replay unavailable.</p>');
      }
    }
    return `<h3>Quant risk replay · Paper only</h3>
      <p>After 20 earlier exits in the same market group, study and direction, a nonpositive average cuts the next simulated entry from $100 to $50. Filters change the displayed exits only.</p>
      <p>Compare net USD after costs with a fixed size using the same total entry dollars. A positive difference favors timing. Drawdown and worst 5% show original → adaptive, using closed trades only. Studies overlap.</p>` + output.join('');
  }

  function comparison(api, series, positions) {
    const rows = Object.entries(rules).map(([key, [label, desc]]) => {
      const results = series.map((s) => s.results[key]).filter(Boolean);
      const open = positions.filter((p) => p.rule === key);
      const sum = (k) => results.reduce((n, s) => n + s[k], 0);
      const n = sum('n'),
        shorts = sum('shorts'),
        net = sum('net'),
        shortNet = sum('shortNet');
      const balance = open.reduce((n, p) => n + p.pnl, 0);
      return api.row(
        `<strong>${label}</strong><small>${desc}</small>`,
        open.filter((p) => p.side > 0).length,
        open.filter((p) => p.side < 0).length,
        open.length ? api.pnl(balance) : '—',
        sum('blocked'),
        n,
        n ? `${((sum('wins') * 100) / n).toFixed(0)}%` : '—',
        pct(net - shortNet, n - shorts),
        pct(shortNet, shorts),
        pct(net, n),
      );
    });
    return api.table(
      'Study|Long open|Short open|Open P&amp;L|Blocked|Closed|Wins|Long avg|Short avg|Net avg',
      rows,
    );
  }

  function primaryLine(filters, markets, api) {
    const { symbol } = filters,
      book = markets?.book;
    if (!markets?.assets[symbol] || !book) return '';
    const p = book.pos[symbol];
    const skipped = book.events.filter(
      (e) =>
        e.s === symbol &&
        e.kind === 'skip' &&
        e.at >= p?.entry_time &&
        e.reason === 'Already held or just exited',
    ).length;
    const status = p
      ? `${side(p.side ?? 1)} ${api.esc(p.frame)} · ${api.esc(p.agent)} since ${api.stamp(p.entry_time)} · ${skipped} further entries blocked by this position in recent activity`
      : 'No position held';
    return `<p class="primary-position"><strong>Markets account · ${api.esc(symbol)}</strong> · ${status}</p>`;
  }

  function blocks(api, catalog, state, markets) {
    const bins = new Map();
    const keys = new Set(catalog.map((s) => s.symbol + '/' + s.frame));
    function add(source, s, f, reason) {
      if (!keys.has(s + '/' + f)) return;
      const key = source + ' · ' + f;
      if (!bins.has(key))
        bins.set(key, { total: 0, cost: 0, btc: 0, session: 0, held: 0, cap: 0, late: 0, other: 0 });
      const b = bins.get(key);
      b.total++;
      const bucket = /Costs|Spread and slippage/.test(reason)
        ? 'cost'
        : /BTC/.test(reason)
          ? 'btc'
          : /session/.test(reason)
            ? 'session'
            : /Occupied|held/.test(reason)
              ? 'held'
              : /cap/i.test(reason)
                ? 'cap'
                : /Late/.test(reason)
                  ? 'late'
                  : 'other';
      b[bucket]++;
    }
    for (const [f, b] of Object.entries(state?.books || {}))
      for (const [, s, , reason] of b.signals) if (reason !== 'Enter') add('Crypto', s, f, reason);
    for (const e of markets?.book.events || [])
      if (e.kind === 'skip') add('Markets', e.s, e.f, e.reason);
    const rows = [...bins].sort().map(([k, v]) => api.row(api.esc(k), ...Object.values(v)));
    return (
      '<h3>Main account · Recent blocks</h3><p>Last 100 decisions per crypto timeframe and 400 Markets events across all instruments. Only the first failed check is recorded.</p>' +
      api.table(
        'Source|Total|Costs|BTC|Session|Held|Cap|Late|Other',
        rows,
        'No recent blocks for this selection.',
      )
    );
  }
  function teamReview(api, all) {
    const { esc, row, table, stamp, pnl } = api;
    const arrow = (x) => x > 0 ? '<b class="up">▲</b>' : x < 0 ? '<b class="down">▼</b>' : '–';
    const labels = Object.entries({
      lower: 'Lower candle vote', parent: 'Repeat parent direction',
      agreement: 'Both agree', adaptive: 'Strategy selection',
    });
    const cards = labels.map(([key, label]) => {
      const scores = all.map((s) => s.review?.scores[key]).filter(Boolean);
      const hits = scores.reduce((n, s) => n + s.hits, 0);
      const total = scores.reduce((n, s) => n + s.n, 0);
      return `<div><span>${label}</span><strong>${total ? (100 * hits / total).toFixed(1) + '%' : '—'}</strong><span>${total ? hits + ' / ' + total + ' correct' : 'Awaiting outcomes'}</span></div>`;
    });
    const missed = all.reduce((n, s) => n + (s.review?.missed || 0), 0);
    const unpriced = all.reduce((n, s) => n + (s.review?.unpriced || 0), 0);
    const returns = labels.map(([key, label]) => {
      const sum = (field) => all.reduce((n, s) => n + (s.review?.returns?.[key]?.[field] || 0), 0);
      const n = sum('n'), windows = sum('windows'), net = sum('net'), gross = sum('gross');
      return row(label, windows, n, n ? sum('wins') : '—', n ? pnl(gross) : '—',
        n ? pnl(gross - net) : '—', n ? pnl(net) : '—',
        windows ? (100 * net / windows).toFixed(2) + ' bp' : '—');
    });
    const rows = all.map((s) => {
      const last = s.review?.last;
      const label = `<b>${esc(s.symbol)} · ${esc(s.frame)}</b>`;
      if (!last) return row(label, s.crypto ? 'Crypto' : 'Markets', '—', '—', '—', esc(s.waiting || 'Waiting for close'), '—');
      const votes = Object.entries(last.votes).map(([name, side]) =>
        `<span class="team-vote">${arrow(side)} ${esc(name)}${last.status[name] ? ' · ' + esc(last.status[name]) : ''}</span>`
      ).join(' ');
      return row(label, esc(last.regime), esc(last.lower) + ' ' + (last.parts.length ? last.parts.map(arrow).join(' ') : 'missing'),
        arrow(last.predictions.lower), votes, esc(s.waiting || last.chosen || 'No selection'), stamp(last.end));
    });
    const sum = (k) => all.reduce((n, s) => n + (s.scaling?.[k] || 0), 0);
    return `<section class="team-review"><h3>Inside the candle · Next direction</h3>
      <p>Markets checks four strategies and crypto checks three. Each can signal independently before shared risk checks. These forecasts are for observation only.</p>
      <div class="team-cards">${cards.join('')}</div>
      <p>▲ Up &nbsp; ▼ Down &nbsp; – No direction. Read smaller candles left to right. The vote predicts the next larger candle. Correct direction does not measure profit. Skipped outcome windows due to gaps · ${missed}</p>
      <h3>One candle after costs</h3>
      ${table('Forecast|Windows|Calls|Net wins|Gross|Costs|Net|Net / window', returns)}
      <p>Matched non-flat parent and lower votes only. $100 per call, held to the next scan after candle close. Abstentions earn zero. Includes spread, slippage and crypto fees. Crypto spread is estimated. No account risk filters. Unpriced exits · ${unpriced}.</p>
      ${table('Instrument|Regime|Inside candle|Vote|Strategy signals before risk|Research pick|Close', rows)}
      <p><b>Staged entry · Four EMA trend</b> &nbsp; ${sum('n')} matched exits · ${sum('adds')} adds · Full ${pnl(sum('base'))} · Staged ${pnl(sum('staged'))}</p>
      <small>Half size initially, one optional add after a favorable move of one ATR. Same exit. The main account stays unchanged.</small></section>`;
  }

  function entryLab(api, all, catalog, state, markets) {
    const { esc, row, table, pnl, stamp } = api;
    const bp = (v) => Number.isFinite(v) ? v.toFixed(2) : '—';
    const readings = all.map((s) => {
      const x = s.lab?.last;
      const label = esc(s.symbol + ' · ' + s.frame);
      const move = x?.moves ? Object.values(x.moves) : [];
      return row(label, s.end ? stamp(s.end) : '—', x?.side ? (x.side > 0 ? 'Long' : 'Short') : '—',
        move.length ? bp(Math.max(...move)) : '—', bp(x?.cost), x?.horizon || '—',
        number(x?.support), number(x?.resistance), esc(x?.channel || '—'),
        esc(s.waiting || x?.reason || 'Awaiting close'));
    });
    const results = ['1', '3', '6', '12', 'dynamic'].map((key) => {
      const sum = (kind, field) => all.reduce((n, s) => n + (s.lab?.scores?.[kind]?.[field] || 0), 0);
      const n = sum(key, 'n'), net = sum(key, 'net');
      const calls = key === 'dynamic' ? sum('accepted', 'n') : n;
      return row(key === 'dynamic' ? 'Selected exit' : key + (key === '1' ? ' bar' : ' bars'),
        n, calls, calls ? sum(key, 'wins') : '—', calls ? pnl(net) : '—', n ? bp(net * 100 / n) : '—');
    });
    const ranking = [], links = [];
    for (const [name, run] of [['Markets', markets?.parallel], ['Crypto', state?.parallel]]) {
      const keys = new Set(catalog.filter((c) => (c.group === 'Crypto') === (name === 'Crypto'))
        .map((c) => c.symbol + ':' + c.frame));
      if (!keys.size || !run) continue;
      if (run.reportDay && /^\d{4}-\d{2}-\d{2}$/.test(run.reportDay)) {
        links.push(`<a href="reports/daily/${run.reportDay}-${name}.md" target="_blank" rel="noopener">${name} · ${run.reportDay} EAT ↗</a>`);
      }
      for (const r of run.ranks || []) {
        if (!keys.has(r.symbol + ':' + r.frame)) continue;
        ranking.push(row(esc(r.symbol), esc(r.frame), esc(r.name), r.n, r.wins, pnl(r.net),
          bp(r.bp), r.ready ? 'Review' : 'Small sample'));
      }
    }
    const pending = all.reduce((n, s) => n + (s.lab?.pending?.length || 0), 0);
    const gaps = all.reduce((n, s) => n + (s.lab?.gaps || 0), 0);
    return `<section class="team-review"><h3>Entry quality · Exit comparison</h3>
      <p>Best historical continuation estimate and round-trip cost in basis points. A selected exit is fixed before the outcome. Opposing signals and nearby levels can veto the test.</p>
      ${table('Instrument|Close|Vote|Move bp|Cost bp|Bars|Support|Resistance|Range|Decision', readings, 'No forecasts for this timeframe.')}
      <p>Matched $100 forecasts · ${pending} pending · ${gaps} discarded after gaps. All results wait for 12 consecutive closes. Skips count as zero per window.</p>
      ${table('Exit|Windows|Calls|Wins|Net|bp / window', results)}
      <h3>Main account · Strategy ranking</h3>
      <p>By instrument and timeframe, ranked by net return on committed capital. Groups with 10 exits across 3 entry days appear first. No automatic promotion.</p>
      ${table('Instrument|Frame|Strategy|Exits|Wins|Net|Return bp|Evidence', ranking, 'No closed main trades for this selection.')}
      <p>Daily reports · All instruments · ${links.join(' &nbsp; ') || 'Awaiting report'}</p></section>`;
  }

  function learningPanel(api, catalog, state, markets, all = []) {
    const { row, table, stamp, pnl, esc } = api;
    const latest = [], lives = [], calls = [], info = [], zones = [];
    const usd = (v) => Number.isFinite(v) ? pnl(v) : '—';
    for (const [name, view] of [['Crypto', state], ['Markets', markets]]) {
      const keys = new Set(catalog.filter((c) => (c.group === 'Crypto') === (name === 'Crypto'))
        .map((c) => c.symbol + ':' + c.frame));
      if (!keys.size) continue;
      const b = view?.learning, primary = view?.book || view;
      if (!b || b.at !== primary.at || b.trial !== primary.start) {
        info.push(name + (view?.learning_error ? ' · Review unavailable' : ' · Waiting for observations'));
        continue;
      }
      const matches = (p) => keys.has(p.symbol + ':' + p.frame);
      if (b.zones) zones.push(...[...Object.values(b.zones.open), ...b.zones.closed].filter(matches));
      const status = b.done ? 'Ended' : api.now() - b.at > 150 ? 'Stale' : 'Observing';
      info.push(`${name} · ${status} since ${stamp(b.start)} · ${b.pending.filter(matches).length} pending · ${b.missed} discarded across account`);
      lives.push(...Object.values(b.open).filter(matches), ...b.closed.filter(matches));
      calls.push(...b.resolved.filter(matches));
      for (const key of keys) {
        const s = b.latest[key];
        if (s) latest.push(row(esc(key), stamp(s.end), esc(s.regime), esc(s.session), esc(s.pattern || '—'),
          esc(s.decisions.join(' / ') || 'No setup')));
      }
    }
    const sum = (items, k) => items.length ? pnl(items.reduce((n, p) => n + p[k], 0)) : '—';
    const arms = [['baseline', 'Standard checks'], ['routed', 'Market conditions'], ['selected', 'Protected selection']];
    if (catalog.some((c) => c.group === 'Crypto')) {
      arms.push(['unfiltered', 'Standard without BTC'], ['noBTC', 'Protected without BTC']);
    }
    const results = arms.map(([key, label]) => {
      const accepted = calls.filter((p) => !p[key]), rejected = calls.filter((p) => p[key]);
      return row(label, accepted.length, accepted.filter((p) => p.net > 0).length,
        sum(accepted, 'one'), sum(accepted, 'net'), sum(accepted, 'lateNet'),
        rejected.length, rejected.filter((p) => p.net > 0).length, sum(rejected, 'net'));
    });
    const groups = new Map();
    for (const p of calls.filter((p) => p.pattern)) {
      const k = [p.symbol, p.frame, p.session, p.pattern].join(' · ');
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k).push(p);
    }
    const metals = [...groups].map(([k, g]) => row(esc(k), g.length, sum(g, 'net'),
      g.filter((p) => !p.selected).length, sum(g.filter((p) => !p.selected), 'net')));
    const timing = lives.sort((a, b) => b.entry - a.entry).slice(0, 80).map((p) =>
      row(esc(p.symbol + ' · ' + p.frame), stamp(p.entry), esc(p.agent), side(p.side),
        esc(p.regime), esc(p.support.join(', ') || '—'), esc(p.oppose.join(', ') || '—'),
        usd(p.best), usd(p.worst), usd(p.oneBar), usd(p.waitNet), usd(p.net ?? p.mark),
        usd(p.giveback), p.partial || p.waitNet == null ? '—' : p.waitNet > p.net ? 'Wait helped' : 'Original as good or better',
        esc(p.reason || 'Open'), p.partial ? 'Partial' : p.samples));
    const pairs = all.map((s) => s.lab?.scores).filter((s) => s?.pairedExit);
    const paired = pairs.reduce((n, s) => n + s.pairedExit.n, 0);
    const pairedNet = (k) => paired ? pnl(pairs.reduce((n, s) => n + s[k].net, 0)) : '—';
    const events = calls.sort((a, b) => b.closed - a.closed).slice(0, 40).map((p) =>
      row(stamp(p.end), esc(p.symbol + ' · ' + p.frame), esc(p.agent), side(p.side),
        esc(p.selected || 'Selected'), usd(p.one), usd(p.net), usd(p.lateNet)));
    const matched = zones.filter((p) => Number.isFinite(p.waitNet));
    const zoneRows = zones.sort((a, b) => b.opened - a.opened).slice(0, 40).map((p) =>
      row(stamp(p.opened), esc(p.symbol + ' · ' + p.frame), side(p.side), number(p.entry),
        number(p.stop), number(p.target), esc(p.reason || 'Open'), usd(p.net), usd(p.waitNet)));
    return `<section class="team-review"><h3>Strategy review · Paper observations</h3>
      <p>${info.join(' / ')}</p>
      <h3>Zone turns · Minute scans</h3>
      <p>Independent $100 paper entries. Compare the same exit after entering on a turn or waiting until the next bar boundary. ${matched.length} matched exits · Turn ${sum(matched, 'net')} · Wait ${sum(matched, 'waitNet')}</p>
      ${table('Entry time|Instrument|Side|Entry|Stop|Target|Status|Turn net|Wait net', zoneRows, 'Waiting for two quotes in a zone and a price turn.')}
      <h3>Closed-candle signals</h3>
      <p>These checks do not change account orders. Each signal is priced at $100 after costs. Compare exits after one and three bars, or enter one bar later with the same third-bar exit.</p>
      ${table('Checks|Calls|Wins|1 bar|3 bars|Wait 1 bar|Skipped|Missed wins|Skipped net', results)}
      <p>Separate dynamic exit study · ${paired} identical accepted entries · One bar ${pairedNet('sameEntry')} · Selected exit ${pairedNet('pairedExit')}</p>
      <h3>Latest strategy decisions</h3>
      ${table('Instrument|Close|Regime|Session|Metal level|Decision', latest, 'Waiting for a new M5 or longer candle.')}
      <h3>Main trade lifecycle</h3><p>Sampled net USD. Partial means some prices are missing. Wait 1 compares a delayed entry with the actual exit. Giveback is the gap from the best prior observed mark to the exit, known only in hindsight. Filter to M1 for its main trades.</p>
      ${table('Instrument|Entry|Strategy|Side|Regime|Supporting|Opposing|Best|Worst|Exit 1|Wait 1|Net / open|Giveback|Entry timing|Exit|Samples', timing, 'Waiting for main positions.')}
      <h3>Metals · Session and level reactions</h3>
      ${table('Instrument · Session · Reaction|Calls|3 bars|Protected|Protected net', metals, 'No complete metals observations in this selection yet.')}
      <h3>Recent signal outcomes</h3>
      ${table('Close|Instrument|Strategy|Side|Decision|1 bar|3 bars|Wait 1', events, 'Three complete bars required.')}
      </section>`;
  }

  function draw(api, selected, filters, state, markets) {
    const { esc, row, table, pnl, stamp, $ } = api;
    const output = $('exp-output'),
      detail = $('exp-detail');
    const catalog = selected.catalog.filter((c) => c.frame !== 'M1');
    if (!catalog.length) {
      output.innerHTML =
        filters.frame === 'M1'
          ? `<p>M1 entries are ${state?.frozen?.includes('M1') ? 'frozen' : 'enabled in the main account'}. Parallel tests use M5, M15, M30 and H1.</p>`
          : '<p>No active series in this selection.</p>';
      detail.innerHTML = learningPanel(api, selected.catalog, state, markets) + entryLab(api, [], selected.catalog, state, markets) + blocks(api, selected.catalog, state, markets);
      return;
    }
    const { all, headers } = sources(catalog, state, markets, api);
    const header = `<div class="exp-mix">${headers.join('')}</div>`;
    if (!all.length) {
      output.innerHTML = header;
      detail.innerHTML = '';
      return;
    }
    const positions = all
      .flatMap((s) => Object.values(s.pos).map((p) => ({ ...p, waiting: s.waiting })))
      .sort((a, b) => b.opened - a.opened);
    const events = all
      .flatMap((s) => s.events.map((e) => ({ ...e, symbol: s.symbol, frame: s.frame })))
      .sort((a, b) => b.at - a.at);
    const checks = all.reduce((n, s) => n + s.bars, 0),
      fresh = all.filter((s) => !s.waiting).length;
    output.innerHTML =
      header +
      `<p>Independent paper tests · ${fresh} / ${catalog.length} current series · ${checks} new candle${checks === 1 ? '' : 's'} evaluated · $100 per simulated entry · M1 excluded</p>` +
      primaryLine(filters, markets, api) +
      learningPanel(api, selected.catalog, state, markets, all) +
      entryLab(api, all, catalog, state, markets) +
      teamReview(api, all) +
      comparison(api, all, positions) +
      riskPanel(api, all, state, markets) +
      `<p>Returns average completed trades after simulated costs. Open P&amp;L is separate. Only market, instrument and timeframe filters apply here.</p>`;
    const holdings = positions.map((p) =>
      row(
        `<b>${esc(p.symbol)} · ${esc(p.frame)}</b>`,
        rules[p.rule][0],
        side(p.side),
        stamp(p.opened),
        number(p.entry),
        number(p.mark),
        number(p.stop),
        number(p.target),
        pnl(p.pnl),
        p.waiting ? `Saved · ${stamp(p.marked)}` : stamp(p.marked),
      ),
    );
    const readings = all
      .sort((a, b) => Number(!b.waiting) - Number(!a.waiting) || b.end - a.end)
      .map((s) => {
        const label = `${esc(s.symbol)} · ${esc(s.frame)}`;
        const link = s.crypto
          ? `data-pair="${esc(s.symbol)}" data-frame="${esc(s.frame)}"`
          : `data-watch-market="${esc(s.symbol)}" data-interval="${esc(s.frame)}"`;
        return row(
          s.waiting ? label : `<button ${link}>${label} ↗</button>`,
          s.ema ? bias(s.bias) : '—',
          esc(decision(s, s.candles)),
          esc(s.waiting || s.confirmation || 'Awaiting new close'),
          esc(s.waiting || s.momentum || 'Awaiting new close'),
          esc(s.waiting || s.guarded || 'Awaiting new close'),
          ...[0, 1, 2, 3].map((i) => number(s.ema?.[i])),
          s.end ? stamp(s.end) : '—',
        );
      });
    const log = events
      .slice(0, 60)
      .map((e) =>
        row(
          stamp(e.at),
          `<b>${esc(e.symbol)} · ${esc(e.frame)}</b>`,
          rules[e.rule][0],
          side(e.side),
          e.kind === 'open' ? 'Opened' : e.kind === 'skip' ? 'Blocked' : 'Closed',
          esc(rules[e.why]?.[0] || e.why),
          number(e.price),
          e.kind === 'close' ? pnl(e.pnl) : '—',
        ),
      );
    const expanded = detail.querySelector('details')?.open;
    detail.innerHTML =
      `<h3>Four EMA trend · Last decision</h3><p>Long requires 5 &gt; 8 &gt; 20 &gt; 50, a rising EMA 50 and a close above the previous high. Short reverses all three checks.</p>` +
      `<div id="forward-readings">${table('Instrument|EMA order|Decision|Confirmed trend|EMA momentum|Guarded breakout|EMA 5|EMA 8|EMA 20|EMA 50|Last close', readings)}</div>` +
      blocks(api, catalog, state, markets) +
      `<h3>Open test positions · ${holdings.length}</h3><div id="forward-holdings">${table('Instrument|Study|Side|Opened|Entry|Mark|Stop|Target|Open P&amp;L|Marked', holdings, 'No open tests in this selection. Entries wait for a new qualifying close.')}</div>` +
      `<h3>Recent test activity</h3><div id="forward-log">${table('Time|Instrument|Study|Side|Event|Reason|Fill|Realized', log, 'No entries or blocked setups recorded yet.')}</div>` +
      `<details ${expanded ? 'open' : ''}><summary>How the nine studies work</summary>
      <p>Compare the two newest studies with Four EMA trend over matching dates. All three use the same trailing exits. Totals here include each study’s full history.</p>
      <p>EMA momentum requires a positive MACD histogram and RSI between 50 and 70 for longs, or a negative histogram and RSI between 30 and 50 for shorts. Guarded breakout also requires a close beyond the prior 20 bars and 12 of the latest 20 candles moving in that direction. A losing stop pauses that direction for three bar lengths on the same instrument and timeframe.</p>
      <p>Confirmed trend began after the original six. It adds a 20-bar directional efficiency minimum of 30%, a maximum distance of 1.5 ATR from EMA 20 and matching EMA 20/50 order and EMA 50 slope on a companion timeframe. M5 checks M15, M15 checks M30, M30 checks H1 and H1 checks M30.</p>
      <p>Each study follows its own signals on new completed candles. Each original strategy has a separate slot. Overlapping simulations share the same quotes and never change the main accounts.</p>
      <p>Crossovers enter in the direction of a fresh cross and can reverse. The four EMA test compares EMA 50 with five closes ago and can join an ongoing trend. It exits on a reversal of EMA 5 and 8.</p>
      <p>Stops start two entry ATRs away. The trail studies and four EMA trend tighten after full candles. Markets also uses a three ATR target and a twelve-bar time limit. Quotes are sampled, so intrabar moves can be missed.</p>
      <p>Shorts are simulated. Borrowing, financing and leverage are excluded. These studies omit portfolio caps and evidence-based sizing. Exposure and results stay out of the primary books.</p></details>`;
  }
  return { draw, decision, teamReview, entryLab, learningPanel, riskPanel };
})();
