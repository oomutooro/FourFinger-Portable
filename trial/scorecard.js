'use strict';
window.scorecard = (() => {
  const cutoff = Date.parse('2026-12-29T13:00:00Z') / 1000;
  const labels = {
    current: 'Original signals',
    trail: 'Original + trail',
    slow: 'EMA 20/50',
    cross: 'EMA 5/8',
    crossTrail: 'EMA 5/8 + trail',
    stack: 'Four EMA trend',
    confirmed: 'Confirmed trend',
    momentum: 'EMA momentum',
    guarded: 'Guarded breakout',
  };
  const total = (rows, key = 'pnl') => rows.reduce((n, p) => n + p[key], 0);
  const day = (t) => Math.floor((t + 10800) / 86400);
  function health(crypto, markets, now, readError, marketError) {
    const warnings = [];
    for (const [name, b, error] of [
      ['Crypto', crypto, readError],
      ['Markets', markets, marketError],
    ]) {
      if (!b || error) warnings.push(name + ' snapshot unavailable.');
      else if (!b.done && (now - b.at > 150 || b.at > now + 10 || now >= b.end))
        warnings.push(name + ' snapshot is stale.');
    }
    return warnings;
  }
  function audit(rows) {
    let gross = 0,
      fees = 0,
      slippage = 0,
      positive = 0,
      mismatches = 0,
      late = 0;
    for (const p of rows) {
      const side = p.side ?? 1;
      const before = p.qty * side * (p.exit / (1 - side * 0.0005) - p.entry / (1 + side * 0.0005));
      const filled = p.qty * side * (p.exit - p.entry);
      const fee = p.qty * (p.entry + p.exit) * 0.001;
      if (
        ![before, filled, fee, p.pnl].every(Number.isFinite) ||
        Math.abs(filled - fee - p.pnl) > 0.00001
      )
        mismatches++;
      gross += before;
      fees += fee;
      slippage += before - filled;
      if (before > 0) positive++;
      const step = { M1: 60, M5: 300, M15: 900, M30: 1800, H1: 3600 }[p.frame];
      if (p.entry_time % step > 45) late++;
    }
    return { gross, fees, slippage, positive, mismatches, late };
  }
  function match(main, studies) {
    const key = (p) =>
      JSON.stringify([p.symbol, p.frame, p.agent, p.side ?? 1, p.entry_time ?? p.opened]);
    const index = new Map(main.map((p) => [key(p), p]));
    const pairs = [];
    for (const p of studies) {
      if (p.rule !== 'current' || !p.agent) continue;
      const id = key(p);
      if (index.has(id)) {
        pairs.push([index.get(id), p]);
        index.delete(id);
      }
    }
    return pairs;
  }
  // Only closed outcomes from new entries count. Ignore incomplete Kampala days.
  function verdict(rows, baseline, at) {
    const ready = (trades) =>
      trades.filter((p) => p.opened >= cutoff && p.closed <= at && day(p.opened) < day(at));
    const sample = ready(rows),
      control = ready(baseline);
    const days = [...new Set(sample.map((p) => day(p.opened)))];
    const result = { n: sample.length, net: total(sample), action: 'Observe' };
    if (sample.length < 30 || days.length < 3) return result;
    const daily = (trades, d) => trades.filter((p) => day(p.opened) === d);
    if (result.net < 0 && days.every((d) => total(daily(sample, d)) < 0))
      result.action = 'Review retirement';
    else if (
      result.net > 0 &&
      control.length >= 30 &&
      days.every((d) => {
        const a = daily(sample, d),
          b = daily(control, d);
        return b.length && total(a) > 0 && total(a) / a.length > total(b) / b.length;
      })
    )
      result.action = 'Review promotion';
    return result;
  }
  const dateEAT = (t) => new Date(day(t) * 86400000).toISOString().slice(0, 10);
  const localHour = (zone) =>
    new Intl.DateTimeFormat('en-GB', { hour: '2-digit', hourCycle: 'h23', timeZone: zone });
  const london = localHour('Europe/London'),
    ny = localHour('America/New_York');
  function session(t) {
    const active = (fmt) => {
      const h = Number(fmt.format(t * 1000));
      return h >= 8 && h < 17;
    };
    return active(london) ? (active(ny) ? 'Overlap' : 'London') : active(ny) ? 'New York' : 'Other';
  }
  function goldReport(api, book, tape) {
    const { row, table, pnl, stamp, esc } = api;
    const info = book.goldEMA;
    if (!info) return '';
    const last = info.last;
    const fills = book.closed.filter(
      (p) => p.symbol === 'XAUUSD' && p.agent === 'Gold EMA 5/8' && p.entry_time >= info.start,
    );
    const live = book.pos.XAUUSD;
    const tagged = tape.filter(
      (p) =>
        p.symbol === 'XAUUSD' &&
        p.rule === 'cross' &&
        p.opened >= info.start &&
        typeof p.emaAligned === 'boolean',
    );
    const line = (label, t) =>
      row(
        label,
        t.length,
        t.filter((p) => p.pnl > 0).length,
        t.length ? pnl(total(t)) : '—',
        t.length ? pnl(total(t) / t.length) : '—',
      );
    const report = [];
    for (const side of [1, -1]) {
      const label = side === 1 ? 'Buy' : 'Sell';
      const test = tagged.filter((p) => p.side === side);
      report.push(
        line(
          label + ' · Main',
          fills.filter((p) => p.side === side),
        ),
        line(label + ' · Study, all', test),
        line(
          label + ' · Study, aligned',
          test.filter((p) => p.emaAligned),
        ),
        line(
          label + ' · Study, opposed or flat',
          test.filter((p) => !p.emaAligned),
        ),
      );
    }
    const sells = tagged.filter((p) => p.side === -1);
    const sessions = [
      ...new Set(sells.map((p) => dateEAT(p.opened) + ' · ' + session(p.opened))),
    ].sort();
    return `<h3>Gold EMA 5/8 · Since ${stamp(info.start)}</h3>
      <p>${info.checks} completed bars checked · ${info.signals} crosses · ${live?.agent === 'Gold EMA 5/8' ? 'Open ' + (live.side === 1 ? 'buy' : 'sell') + ' ' + pnl(live.pnl) : 'No open crossover trade'}.
      M5 range reversals paused. ${last ? 'Last cross · ' + stamp(last.at) + ' · ' + esc(last.frame) + ' ' + (last.side === 1 ? 'buy' : 'sell') + ' · ' + esc(last.outcome) : 'Waiting for a fresh cross.'}</p>
      ${table('After costs|Exits|Wins|Net|Mean', report, '')}
      <p>Main entries require EMA 20/50 alignment and portfolio approval. Aligned and opposed rows split the same independent study. Its positions can overlap. A dash means no completed trades.</p>
      ${table(
        'Study sells by entry date (EAT) and session|Exits|Wins|Net|Mean',
        sessions.map((k) =>
          line(
            k,
            sells.filter((p) => dateEAT(p.opened) + ' · ' + session(p.opened) === k),
          ),
        ),
        'Waiting for new gold sell exits.',
      )}
      ${table(
        'Gold crossover blocks|Count',
        Object.entries(info.blocks).map(([reason, n]) => row(esc(reason), n)),
        'No crossover blocks yet.',
      )}`;
  }
  function trailReport(api, tape, start, positions) {
    const { row, table, pnl, stamp } = api;
    const trades = tape.filter((p) => p.opened >= start && p.agent);
    const trail = trades.filter((p) => p.rule === 'trail');
    const pairs = match(trail, trades);
    const dates = [...new Set(pairs.map(([p]) => dateEAT(p.opened)))].sort();
    const line = (label, ps) => {
      const a = total(ps.map((x) => x[0])),
        b = total(ps.map((x) => x[1]));
      return row(label, ps.length, pnl(b), pnl(a), pnl(a - b));
    };
    const rows = dates.map((k) =>
      line(
        k,
        pairs.filter(([p]) => dateEAT(p.opened) === k),
      ),
    );
    if (pairs.length) rows.push(line('All matched', pairs));
    if (positions) {
      const all = trades.concat(positions.filter((p) => p.opened >= start && p.agent));
      const marked = match(
        all.filter((p) => p.rule === 'trail'),
        all,
      );
      if (marked.length) rows.push(line('Including open marks', marked));
    }
    return `<h3>Crypto · Does trailing help?</h3>
      <p>Since ${stamp(start)} · Same instrument, frame, strategy, direction and entry second. Dated rows require two closed exits. ${trail.length - pairs.length} trailing exits lack a closed match. The last comparison includes open P&amp;L when snapshots agree.</p>
      ${table('Entry date (EAT)|Pairs|Original|Trailing|Difference', rows, 'Waiting for paired exits.')}`;
  }
  function draw(api, crypto, markets, saved) {
    const { pnl, stamp, row, table, esc } = api;
    const main = markets?.book;
    const books = Object.entries(crypto?.books ?? {});
    const coins = books.flatMap(([frame, b]) => b.closed.map((p) => ({ ...p, frame })));
    const assets = main?.closed ?? [];
    const wins = (rows) => rows.filter((p) => p.pnl > 0).length;
    const card = (label, rows, count) =>
      `<div>${label}<strong>${pnl(total(rows))}</strong>${wins(rows)} wins / ${rows.length} exits · ${count} open</div>`;
    let html =
      '<h1>Strategy performance centre</h1><p>Paper results in USD after simulated costs. Open trades are excluded from realized totals. Gold is part of Markets.</p><div class="audit-totals">';
    if (crypto)
      html += card(
        'Crypto',
        coins,
        books.reduce((n, [, b]) => n + Object.keys(b.pos).length, 0),
      );
    if (main)
      html +=
        card('Markets', assets, Object.keys(main.pos).length) +
        card(
          'Gold · XAUUSD',
          assets.filter((p) => p.symbol === 'XAUUSD'),
          Number(Boolean(main.pos.XAUUSD)),
        );
    html += '</div>';
    if (crypto) {
      const check = audit(coins);
      const trend = coins.filter((p) => p.agent === 'trend');
      const groups = books.map(([f, b]) => [f, b.closed]);
      for (const side of [1, -1])
        groups.push([
          side === 1 ? 'All longs' : 'All shorts',
          coins.filter((p) => (p.side ?? 1) === side),
        ]);
      const rows = groups.map(([name, t]) => {
        const a = audit(t);
        return row(
          name,
          t.length,
          a.positive,
          wins(t),
          pnl(a.gross),
          pnl(-a.slippage),
          pnl(-a.fees),
          pnl(total(t)),
          t.filter((p) => p.exit_reason === 'Stop').length,
        );
      });
      const rangeTrend = trend.filter((p) => p.condition === 'Range');
      html += `<article class="section"><h2>Crypto · Where the money went</h2>
      <p>Trend entries in a range · ${pnl(total(rangeTrend))}. Other crypto exits · ${pnl(total(coins) - total(rangeTrend))}. A skipped trade might have freed a slot for another entry, so this split cannot predict a new account balance.</p>
      <p>${check.positive} positive moves before costs, ${wins(coins)} net wins. ${trend.filter((p) => p.condition === 'Range').length} of ${trend.length} trend entries were tagged as ranging. ${check.late} entries exceeded the 45-second window.</p>
      ${table('Scope|Exits|Up before costs|Net wins|Before costs|Slippage|Fees|Net|Stops', rows, 'No exits')}
      <p>Pre-cost moves reverse the modeled 0.05% slippage per side at recorded fills. Fees are 0.10% each way. ${check.mismatches} P&amp;L mismatches. ${coins.filter((p) => p.recorded_pnl !== undefined).length} legacy shorts use corrected fees. Direction rows overlap timeframes.</p>
      <p>Recorded evidence on closed crypto trades · ${coins.filter((p) => p.evidence === 'Evidence-positive').length} positive, ${coins.filter((p) => p.evidence === 'Insufficient evidence').length} insufficient, ${coins.filter((p) => p.evidence === 'No short history').length} without short history. Vetoed signals never become fills.</p></article>`;
    }
    if (main) {
      const groups = [...new Set(assets.map((p) => p.agent))].sort();
      html +=
        '<article class="section"><h2>Markets · Main strategies</h2>' +
        table(
          'Strategy|Exits|Wins|Long net|Short net|Net',
          groups.map((name) => {
            const t = assets.filter((p) => p.agent === name);
            return row(
              esc(name),
              t.length,
              wins(t),
              pnl(total(t.filter((p) => p.side !== -1))),
              pnl(total(t.filter((p) => p.side === -1))),
              pnl(total(t)),
            );
          }),
          'No closed trades',
        ) +
        '</article>';
    }

    if (crypto?.policy || main?.policy) {
      html += '<article class="section"><h2>Entry and capital protection</h2>';
      for (const [name, book, trades] of [
        ['Gold', main, assets.filter((p) => p.symbol === 'XAUUSD')],
        ['Crypto', crypto, coins],
      ]) {
        if (!book?.policy) continue;
        const current = trades.filter((p) => p.policy === book.policy);
        const held =
          name === 'Gold'
            ? [main.pos.XAUUSD].filter(Boolean)
            : books.flatMap(([, b]) => Object.values(b.pos));
        const tracked = held.filter((p) => p.policy === book.policy);
        const blocks = Object.entries(book.policyBlocks || {}).sort((a, b) => b[1] - a[1]);
        html += `<h3>${name} · ${esc(book.policy)} since ${stamp(book.policyStart)}</h3>
          <p>${current.length} new-policy exits · ${pnl(total(current))} realized · ${current.filter((p) => p.exit_reason === 'Profit retracement').length} profit retracement exits. Earlier positions keep their original rules.</p>`;
        if (held.length) {
          html += `<p>${tracked.length} of ${held.length} open positions use the new protection. After net profit reaches the initial stop risk, a fall to half the observed peak triggers an exit at the next sampled price.</p>`;
        }
        if (name === 'Gold') {
          const focus = [1, -1].map((side) => {
            const group = current.filter((p) => p.side === side);
            const confirmed = group.filter((p) => p.confirmedTrend);
            return row(
              side === 1 ? 'Buy' : 'Sell',
              group.length,
              wins(group),
              pnl(total(group)),
              confirmed.length,
              pnl(total(confirmed)),
            );
          });
          html += table(
            'Gold direction|Exits|Wins|Net|Confirmed trend exits|Confirmed net',
            focus,
            '',
          );
        }
        html += table(
          'Additional entry checks|Blocked signals',
          blocks.map(([k, n]) => row(esc(k), n)),
          'No additional blocks recorded.',
        );
      }
      html += '</article>';
    }
    html +=
      '<article class="section"><h2>Parallel studies · Decision log</h2><p>Each study is a separate simulation. The worker never promotes or retires a strategy automatically. Review uses new entries from 29 Dec 2026 at 16:00 EAT. The last columns exclude the current Kampala day.</p>';
    for (const [source, snap, book] of [
      ['markets', markets, main],
      ['crypto', crypto, crypto],
    ]) {
      if (!book) continue;
      const name = source === 'markets' ? 'Markets' : 'Crypto';
      html +=
        '<h3>' +
        name +
        ' · ' +
        stamp(book.at) +
        (book.done ? ' · Finished' : ' · Last snapshot') +
        '</h3>';
      const run = snap.parallel;
      const valid = (b) => b && b.trial === book.start && b.end === book.end && b.at === book.at;
      const learn = snap.learning;
      if (valid(learn)) {
        html += `<p>Learning · ${learn.resolved.length} resolved, ${learn.pending.length} pending, ${learn.missed} missed. ${learn.resolved.filter((p) => !p.selected).length} resolved setups passed selection. Zone exits · ${learn.zones?.closed?.length ?? 0}. Research only.</p>`;
      } else html += '<p>Learning checkpoint unavailable.</p>';
      if (!valid(run) || run.version !== 1) {
        html += '<p>Waiting for a matching study checkpoint.</p>';
        continue;
      }
      const series = Object.values(run.series);
      const backup = saved?.[source];
      const data = run.riskTape
        ? run
        : backup?.trial === book.start && backup.end === book.end && backup.at <= book.at
          ? backup
          : null;
      const tape = data?.riskTape ?? [];
      if (source === 'markets') html += goldReport(api, book, tape);
      if (source === 'crypto' && data && book.policyStart)
        html += trailReport(
          api,
          tape,
          book.policyStart,
          data.at === book.at ? series.flatMap((s) => Object.values(s.pos)) : null,
        );
      const baseline = tape.filter((p) => p.rule === 'current');
      const positions = series.flatMap((s) => Object.values(s.pos));
      const rows = Object.entries(labels)
        .sort(([a], [b]) => Number(b === 'confirmed') - Number(a === 'confirmed'))
        .map(([key, label]) => {
          const stats = series.map((s) => s.results[key]).filter(Boolean);
          const open = positions.filter((p) => p.rule === key);
          const n = total(stats, 'n'),
            net = total(stats, 'net');
          const t = tape.filter((p) => p.rule === key);
          const review = verdict(t, baseline, data?.at ?? 0);
          const mismatch =
            data && data.at === book.at && (t.length !== n || Math.abs(total(t) - net) > 0.00001);
          let action = review.action;
          if (action === 'Observe' && n >= 30 && net < 0) action = 'Investigate losses';
          if (!data) action = 'Awaiting fills';
          else if (mismatch) action = 'Investigate ledger';
          else if (data.at !== book.at && action.startsWith('Review')) action = 'Refresh fills';
          if (run.pausedStudies?.[key] && !mismatch) action = 'Entries paused';
          return row(
            label,
            n,
            total(stats, 'wins'),
            pnl(net),
            open.length,
            pnl(total(open)),
            data ? review.n : '—',
            review.n ? pnl(review.net) : '—',
            action,
          );
        });
      html += table(
        'Independent study|Exits|Wins|Net|Open|Open P&L|Review exits|Review net|Decision',
        rows,
        'No studies',
      );
      if (data)
        html +=
          '<p>Review fills through ' +
          stamp(data.at) +
          (data !== run ? ' · Reopen Dashboard.cmd to refresh the saved comparison.' : '') +
          '</p>';
      else html += '<p>Open Dashboard.cmd to load fills for comparison.</p>';
      if (source === 'markets' && data && baseline.every((p) => p.agent)) {
        const comparable = assets.filter(
          (p) => p.entry_time >= run.start && p.exit_time <= data.at,
        );
        const pairs = match(comparable, baseline);
        const paired = new Set(pairs.map(([p]) => p));
        const others = comparable.filter((p) => !paired.has(p));
        html += `<h3>Where the original study differs</h3><p>Of ${baseline.length} long-only study exits, ${pairs.length} match main entries by instrument, timeframe, strategy, direction and exact second. Those earned ${pnl(total([...paired]))} in Markets and ${pnl(total(pairs.map(([, p]) => p)))} in the study.</p>
        <p>Other main exits since the study started · ${others.length} for ${pnl(total(others))}, including ${others.filter((p) => p.side === -1).length} shorts. The main portfolio limits exposure and holds one position per instrument. Unmatched trades can also reflect different close times.</p>`;
      }
      if (source === 'markets' && data) {
        const focus = ['cross', 'slow', 'confirmed', 'stack', 'momentum', 'current', 'trail'].map(
          (k) => {
            const gold = tape.filter((p) => p.symbol === 'XAUUSD' && p.rule === k);
            return row(
              labels[k],
              gold.length,
              wins(gold),
              pnl(total(gold)),
              pnl(total(gold.filter((p) => p.opened >= cutoff))),
            );
          },
        );
        html +=
          '<h3>Gold · Priority studies</h3>' +
          table('Study|Exits|Wins|Net|Net since review start', focus, 'No gold study fills');
      }
      const tests = [];
      for (const [key, label] of [
        ['lower', 'Lower timeframe'],
        ['parent', 'Parent timeframe'],
        ['agreement', 'Agreement'],
      ]) {
        const values = series.map((s) => s.review?.returns?.[key]).filter(Boolean);
        tests.push(
          row(
            label,
            total(values, 'n'),
            total(values, 'wins'),
            pnl(total(values, 'gross')),
            pnl(total(values, 'net')),
          ),
        );
      }
      for (const key of ['baseline', 'accepted']) {
        const values = series
          .flatMap((s) => Object.values(s.lab?.days ?? {}))
          .map((d) => d[key])
          .filter(Boolean);
        tests.push(
          row(
            'Entry lab · ' + key,
            total(values, 'n'),
            total(values, 'wins'),
            '—',
            pnl(total(values, 'net')),
          ),
        );
      }
      const paired = series
        .map((s) => s.lab?.scores)
        .filter((s) => s?.sameEntry?.n && s.sameEntry.n === s.pairedExit?.n);
      for (const [label, key] of [
        ['Matched · one bar', 'sameEntry'],
        ['Matched · chosen exit', 'pairedExit'],
      ]) {
        const values = paired.map((s) => s[key]);
        tests.push(
          row(
            label,
            total(values, 'n'),
            total(values, 'wins'),
            '—',
            values.length ? pnl(total(values, 'net')) : '—',
          ),
        );
      }
      if (valid(learn)) {
        const chosen = learn.resolved.filter(
          (p) => p.selected === '' && Number.isFinite(p.lateNet),
        );
        for (const [label, key] of [
          ['Selected · immediate', 'net'],
          ['Selected · one bar later', 'lateNet'],
        ]) {
          tests.push(
            row(
              label,
              chosen.length,
              chosen.filter((p) => p[key] > 0).length,
              '—',
              pnl(total(chosen, key)),
            ),
          );
        }
      }
      html +=
        '<h3>Forecasts · Overlapping windows, excluded from account totals</h3>' +
        table('Test|Scored calls|Wins|Gross|Net', tests, 'No resolved calls');
    }
    return (
      html +
      '<p>Review requires 30 exits over at least three past entry dates. Retirement review requires losses on every such date. Promotion review requires a profit and higher average net per trade than original signals each date, with 30 control exits overall. Check exposure and drawdown before any change. These thresholds are screening choices, not proof of an edge.</p></article>'
    );
  }
  return { draw, health, audit, match, verdict, goldReport, trailReport, session };
})();
