'use strict';
window.experimentUI = (() => {
  const variants = {
    current: [
      'Current rules',
      'Keep the existing entry, stop and exit rules, including the cost check.',
    ],
    alignment: [
      'EMA 5 above 8',
      'Allow an existing entry only when EMA 5 is above EMA 8. Keep the original exits.',
    ],
    trend: [
      'Rising EMA 50',
      'Require the close above EMA 50 and EMA 50 above its value five candles ago.',
    ],
    regime: [
      'Market condition',
      'Allow Bounce and Range reversal in a range. Allow the other strategies only in rising markets.',
    ],
    trail: [
      'Trailing stop',
      'Raise the stop to two entry ATRs below the highest completed bid high. Apply it from the next candle and keep the original exits.',
    ],
    target: [
      '2 ATR target',
      'Set the profit target two entry ATRs above the fill. This replaces the three ATR target for Markets and adds a target for crypto.',
    ],
    cross: [
      'EMA 5/8 cross',
      'Enter after EMA 5 crosses above EMA 8. Exit after a downward cross or a standard stop, target or time limit. Act on crosses at the next open.',
    ],
    confirmed: [
      'Cross + EMA 50',
      'Take the same upward cross only above a rising EMA 50. Keep the crossover exits.',
    ],
    crossTrail: [
      'Cross + trail',
      'Exploratory follow-up on the same history. Combine EMA 5/8 crossovers with a stop that trails the highest completed bid high by two entry ATRs.',
    ],
  };
  const key = (s) => `${s.symbol}/${s.frame}`;
  const pct = (n) =>
    n === null
      ? '—'
      : `<b class="${n > 0 ? 'up' : n < 0 ? 'down' : ''}">${n > 0 ? '+' : ''}${(n * 100).toFixed(3)}%</b>`;
  const standalone = (id) => ['cross', 'confirmed', 'crossTrail'].includes(id);

  // Reject a mismatched report before pooling any returns with the selected series.
  function indexReport(report, base) {
    const index = new Map();
    if (
      report?.version !== 1 ||
      !report.screen ||
      report.screen !== base?.screen ||
      !Array.isArray(report.series)
    )
      return index;
    for (const s of report.series) {
      if (!s) continue;
      const id = key(s);
      if (
        index.has(id) ||
        !(s.from > 0 && s.from < s.split && s.split < s.until && s.until <= s.start)
      ) {
        index.set(id, null);
        continue;
      }
      const valid = Object.keys(variants).every((k) => {
        const pair = s.tests?.[k];
        return (
          Array.isArray(pair) &&
          pair.length === 2 &&
          pair.every(
            (period, i) =>
              Array.isArray(period) &&
              period.every(
                (r) =>
                  Array.isArray(r) &&
                  typeof r[0] === 'string' &&
                  typeof r[1] === 'string' &&
                  Number.isFinite(r[2]) &&
                  Number.isFinite(r[3]) &&
                  Number.isFinite(r[4]) &&
                  typeof r[5] === 'string' &&
                  (i ? s.split : s.from) <= r[2] &&
                  r[2] < r[3] &&
                  r[3] <= (i ? s.until : s.split),
              ),
          )
        );
      });
      index.set(id, valid ? s : null);
    }
    return index;
  }

  function compare(series, filters) {
    return Object.entries(variants)
      .filter(([id]) => !filters.agent || !standalone(id))
      .map(([id, [title, description]]) => {
        const periods = [[], []];
        for (const s of series) {
          s.tests[id].forEach((rows, i) => {
            for (const [agent, condition, entryTime, exitTime, net, reason] of rows) {
              if (filters.agent && filters.agent !== agent) continue;
              if (filters.condition && filters.condition !== condition) continue;
              periods[i].push({
                agent,
                condition,
                entryTime,
                exitTime,
                net,
                reason,
                group: s.group,
                symbol: s.symbol,
                frame: s.frame,
              });
            }
          });
        }
        const [early, late] = periods.map(window.strategyStats.metrics);
        return { id, title, description, early, late, trades: periods[1] };
      });
  }

  function watch(api, catalog, state, markets) {
    const { stamp, esc, row, table, now } = api;
    const readings = catalog
      .map(({ group, symbol, frame }) => {
        const crypto = group === 'Crypto',
          book = crypto ? state : markets?.book;
        const q = markets?.assets[symbol];
        const series = crypto ? state?.monitor?.markets?.[frame]?.[symbol] : q?.bars[frame];
        const seconds =
          60 *
          (crypto
            ? state?.monitor?.minutes?.[frame] || { M1: 1, M5: 5, M15: 15, M30: 30, H1: 60 }[frame]
            : markets?.frames[frame]);
        const pair = window.technicals.emaPair(series?.candles, crypto);
        const end = pair ? series.candles[pair.five.length - 1][0] + seconds : null;
        const age = now() - book?.at;
        let status = 'Fresh';
        if (book?.done || now() >= book?.end) status = 'Trial ended';
        else if (!book) status = 'Waiting';
        else if (age > 150 || age < -10) status = 'Stale snapshot';
        else if (!crypto && q?.status !== 'Fresh') status = q?.status || 'Unavailable';
        else if (!crypto && q?.session) status = 'Session closed';
        else if (!pair || !Number.isFinite(end) || end > book.at) status = 'Waiting for bars';
        else if (book.at - end > seconds + 150) status = 'Old candles';
        if (crypto && state?.frozen?.includes(frame)) status = 'Frozen · ' + status;
        const last = pair?.last,
          at = last ? last.at + seconds : 0;
        const relative = !pair
          ? '—'
          : pair.direction === 0
            ? 'Equal'
            : pair.direction > 0
              ? '<b class="up">5 above 8</b>'
              : '<b class="down">5 below 8</b>';
        const cost = series?.costCheck;
        const value = (v) =>
          v == null ? '—' : v.toLocaleString('en-US', { maximumSignificantDigits: 7 });
        const label = `${esc(symbol)} · ${esc(frame)}`;
        const link = crypto
          ? `data-pair="${esc(symbol)}" data-frame="${esc(frame)}"`
          : `data-watch-market="${esc(symbol)}" data-interval="${esc(frame)}"`;
        return {
          at,
          cells: row(
            pair ? `<button ${link} title="Open chart">${label} ↗</button>` : label,
            relative,
            last ? `${last.up ? '↑' : '↓'} ${stamp(at)}` : '—',
            last ? last.age : '—',
            value(pair?.five.at(-1)),
            value(pair?.eight.at(-1)),
            value(pair?.twenty.at(-1)),
            value(pair?.fifty.at(-1)),
            !pair ? '—' : pair.bias > 0 ? 'Bullish' : pair.bias < 0 ? 'Bearish' : 'Mixed',
            esc(status),
            cost ? `<span title="${esc(cost.reason)}">${cost.passed ? 'Pass' : 'Blocked'}</span>` : '—',
            end ? stamp(end) : '—',
          ),
        };
      })
      .sort((a, b) => b.at - a.at);
    return (
      `<p>Completed candles · Latest crosses first · ${catalog.length} series. The watch follows market, instrument and timeframe filters.</p>` +
      table(
        'Instrument|EMA position|5/8 cross at close|Bars ago|EMA 5|EMA 8|EMA 20|EMA 50|Order|Feed|Long cost check|Last close',
        readings.map((r) => r.cells),
        'No series for these filters.',
      )
    );
  }
  function create(api) {
    const { $, row, table, esc, stamp } = api;
    const index = indexReport(window.experimentData, window.backtestData);
    const output = $('exp-output'),
      detail = $('exp-detail');
    let tab = 'rules',
      chosen = 'cross',
      refresh;
    function showRules(selected, filters, state) {
      const active = selected.series.filter((s) => s.frame !== 'M1');
      const included = active
        .map((s) => {
          const match = index.get(key(s));
          return match && match.start === s.start && match.until === s.until && match.group === s.group
            ? match
            : null;
        })
        .filter(Boolean);
      if (!included.length || included.length !== active.length) {
        output.innerHTML =
          filters.frame === 'M1'
            ? `<p>M1 entries are ${state?.frozen?.includes('M1') ? 'frozen' : 'enabled in the main account'}. EMA watch remains available.</p>`
            : '<p>Matching rule tests unavailable. Rebuild the experiment report for this history.</p>';
        detail.innerHTML = '';
        return;
      }
      const results = compare(included, filters);
      const current = results.find((r) => r.id === chosen) || results[0];
      const scale = Math.max(...results.map((r) => Math.abs(r.late.avg))) || 1;
      const rows = results.map((r) => {
        const selected = r === current;
        const { late, early } = r;
        const width = (48 * Math.abs(late.avg)) / scale;
        const bar = `<span class="exp-bar" aria-hidden="true"><i class="${late.avg > 0 ? 'gain' : 'loss'}" style="width:${width}%"></i></span>`;
        const button = `<button data-rule="${r.id}" aria-pressed="${selected}">${r.title}</button>`;
        return {
          ...row(
            button,
            early.count,
            pct(early.avg),
            late.count,
            `${bar}${pct(late.avg)}`,
            late.count ? `${(late.win * 100).toFixed(1)}%` : '—',
            pct(late.worst),
          ),
          selected,
        };
      });
      output.innerHTML =
        `<p>Research only · First 70% vs final 30% of each series · Average net return per trade after simulated costs · M1 excluded</p>` +
        table('Rule|Early trades|Early avg|Later trades|Later avg|Later wins|Worst later trade', rows);
      const { title, description, trades, late } = current;
      const open = detail.querySelector('details')?.open;
      const sample =
        late.count === 0 ? 'No later trades.' : late.count < 30 ? 'Small later sample.' : '';
      const warning = filters.agent ? ' Select All strategies to include standalone crossovers.' : '';
      const groups = [...new Set(included.map((s) => s.group))];
      const breakdown =
        groups.length < 2
          ? ''
          : `<div class="exp-mix">${groups
              .map((group) => {
                const subset = window.strategyStats.metrics(trades.filter((t) => t.group === group));
                return `<span>${esc(group)} · ${subset.count} later · ${pct(subset.avg)}</span>`;
              })
              .join('')}</div>`;
      const log = trades
        .sort((a, b) => b.exitTime - a.exitTime)
        .map((t) =>
          row(
            `<b>${esc(t.symbol)} · ${esc(t.frame)}</b>`,
            esc(t.agent),
            esc(t.condition),
            stamp(t.entryTime),
            stamp(t.exitTime),
            esc(t.reason),
            pct(t.net),
          ),
        );
      detail.innerHTML =
        `<p><strong>${title}</strong> · ${description}</p>
       <p>Each period starts flat. Positions still open at the end close at the final price with costs. Results pool individual trades across ${included.length} series. <span class="warn">${sample}${warning}</span></p>${breakdown}` +
        (log.length
          ? `<details ${open ? 'open' : ''}><summary>Inspect ${log.length} later trade${log.length === 1 ? '' : 's'} · ${trades.filter((t) => t.reason === 'Period end').length} closed at period end</summary>` +
            table('Instrument|Strategy|Condition|Entry|Exit|Reason|Net', log) +
            '</details>'
          : '');
    }
    function mode(value) {
      tab = value;
      for (const name of ['rules', 'live', 'watch'])
        $('exp-' + name).setAttribute('aria-pressed', String(value === name));
      refresh?.();
    }
    for (const name of ['rules', 'live', 'watch']) $('exp-' + name).onclick = () => mode(name);
    if (window.location?.hash === '#ema-watch') mode('watch');
    if (window.location?.hash === '#parallel') mode('live');
    output.addEventListener('click', (event) => {
      const rule = event.target.closest('[data-rule]')?.dataset.rule;
      if (rule && Object.hasOwn(variants, rule)) {
        chosen = rule;
        const left = output.querySelector('.scroll')?.scrollLeft;
        refresh();
        const scroll = output.querySelector('.scroll');
        if (scroll) scroll.scrollLeft = left || 0;
        output.querySelector('[aria-pressed="true"]')?.focus({ preventScroll: true });
      }
    });
    return {
      draw(selected, filters, state, markets) {
        refresh = () => {
          if (tab === 'live') {
            window.forwardUI.draw(api, selected, filters, state, markets);
          } else if (tab === 'watch') {
            const catalog = selected.catalog.filter((s) => s.frame !== 'M1' || filters.frame === 'M1');
            output.innerHTML = watch(api, catalog, state, markets);
            detail.innerHTML =
              '<p>Observation only · The cost check uses the latest saved quote. Other entry and risk checks still apply. Select Review M1 to inspect one-minute candles.</p>';
          } else showRules(selected, filters, state);
        };
        refresh();
      },
    };
  }
  return { create };
})();
