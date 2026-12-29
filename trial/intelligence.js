'use strict';

window.strategyUI = (() => {
  let api,
    experiments,
    state,
    markets,
    data,
    filters,
    page = 0;
  const pageSize = 12;

  const stats = window.strategyStats;
  const all = {
    group: 'All markets',
    symbol: 'All instruments',
    frame: 'All timeframes',
    condition: 'All conditions',
    agent: 'All strategies',
  };
  const frames = ['M1', 'M5', 'M15', 'M30', 'H1'];
  const unique = (values) => [...new Set(values)].filter(Boolean);
  const count = (n) => n.toLocaleString('en-US');
  const frozen = (f) => state?.frozen?.includes(f);
  const name = (k, v) =>
    k === 'frame' && frozen(v) ? `${v} · frozen` : k === 'agent' ? v[0].toUpperCase() + v.slice(1) : v;

  function pct(n) {
    return Number.isFinite(n)
      ? `${n > 0 ? '+' : ''}${(n * 100).toFixed(Math.abs(n) < 0.001 ? 3 : 2)}%`
      : '—';
  }
  const painted = (n) => `<b class="${n > 0 ? 'up' : n < 0 ? 'down' : 'muted'}">${pct(n)}</b>`;
  const win = (v) => (v == null ? '—' : (v * 100).toFixed(0) + '%');
  const factor = (v) => (v == null ? '—' : v === Infinity ? 'No losses' : v.toFixed(2));
  function resetFilters(gold = false) {
    filters = {
      group: gold ? 'Metals' : '',
      symbol: gold ? 'XAUUSD' : '',
      frame: '',
      condition: '',
      agent: '',
    };
    page = 0;
    render();
  }
  function renderFilters() {
    // Resolve each selection before building dependent options. A hidden filter must never survive.
    function populate(k, values) {
      if (!values.includes(filters[k])) filters[k] = '';
      const el = api.$('lab-' + k);
      const opts = [new Option(all[k], ''), ...values.map((v) => new Option(name(k, v), v))];
      if (
        opts.length !== el.options.length ||
        opts.some((o, i) => o.value !== el.options[i]?.value || o.text !== el.options[i]?.text)
      )
        el.replaceChildren(...opts);
      el.value = filters[k];
    }
    populate('group', unique(data.catalog.map((x) => x.group)));
    const group = data.catalog.filter((x) => !filters.group || x.group === filters.group);
    populate('symbol', unique(group.map((x) => x.symbol)).sort());
    const symbols = group.filter((x) => !filters.symbol || x.symbol === filters.symbol);
    populate(
      'frame',
      frames.filter((f) => symbols.some((x) => x.frame === f)),
    );
    const universe = symbols.filter((x) => !filters.frame || x.frame === filters.frame);
    populate('condition', ['Rising', 'Range', 'Falling', 'Unknown']);
    populate(
      'agent',
      unique(
        universe.flatMap((x) =>
          x.group === 'Crypto' ? stats.strategies.crypto : stats.strategies.markets,
        ),
      ),
    );
  }

  function evidenceLabel(cell) {
    if (cell.enough && cell.positive) return 'Evidence positive';
    if (cell.enough) return 'Evidence negative';
    return 'Insufficient evidence';
  }

  function evidenceClass(cell) {
    if (cell.enough && cell.positive) return 'good';
    if (cell.enough) return 'block';
    return '';
  }

  function renderSummary(result) {
    const h = stats.metrics(result.history),
      p = stats.metrics(result.paper);
    const positive = result.cells.filter((x) => x.positive).length;
    const reviewed = result.cells.filter((x) => x.enough).length;
    const comparison = api.$('cost-comparison');
    comparison.hidden = !data.screen;
    if (data.screen) {
      const before = stats.metrics(result.baseline);
      const summary = (title, m) =>
        `<div><small>${title}</small><strong>${painted(m.avg)}</strong><small>${count(m.count)} closed · ${m.count ? win(m.win) + ' wins' : 'no sample'}</small></div>`;
      comparison.innerHTML = `<div class="row"><h2>Cost filter comparison</h2><small>Mean return per trade · Same historical candles</small></div>
      <div class="test-pair">${summary('Original rules', before)}${summary('With cost filter', h)}
        <div><small>Closed paper trades using filter</small><strong>${result.forward.length}</strong><small>Prior rules · ${p.count - result.forward.length} excluded from review</small></div></div>
        <p class="detail">Historical tests use estimated spreads. The filter checks price movement against costs. It cannot ensure a profit.</p>`;
    }
    const symbols = unique(result.catalog.map((x) => x.symbol)).length;
    const coverage = `${symbols} instrument${symbols === 1 ? '' : 's'} · ${result.series.length} historical series`;
    const costs = api.$('lab-costs');
    costs.hidden =
      !p.count ||
      !result.paper.every((t) => Number.isFinite(t.gross)) ||
      result.catalog.some((t) => t.group !== 'Crypto');
    if (!costs.hidden) {
      const gross = result.paper.reduce((sum, t) => sum + t.gross, 0);
      costs.innerHTML = `<strong>Crypto paper results</strong>
        <span><small>Before costs</small>${api.pnl(gross)}</span>
        <span><small>Fees and slippage</small>${api.pnl(p.dollars - gross)}</span>
        <span><small>After costs</small>${api.pnl(p.dollars)}</span>
        <span><small>Average per trade</small>${painted(p.avg)}</span>`;
    }
    api.$('lab-coverage').textContent =
      coverage + (state?.frozen?.length ? ` · ${state.frozen.join(', ')} entries frozen` : '');
    api.$('lab-summary').innerHTML = `<div class="lab-kpis">
      <article><span>Filtered historical trades</span><strong>${count(h.count)}</strong><small>${h.count ? win(h.win) + ' wins' : 'No closed tests'} · ${result.unfinished.length} unfinished</small></article>
      <article><span>Forward paper trades</span><strong>${p.count}</strong><small>${p.count ? win(p.win) + ' wins' : 'No exits'} · ${result.open.length} open</small></article>
      <article><span>Realized paper P&amp;L</span><strong>${p.count ? api.pnl(p.dollars) : '—'}</strong><small>After simulated costs</small></article>
      <article><span>Setups meeting minimums</span><strong>${reviewed} <small>of ${result.cells.length}</small></strong><small>${reviewed ? positive + ' positive in both tests' : 'Collecting evidence'}</small></article>
    </div>`;
    api.$('lab-periods').innerHTML = api.table(
      'Instrument|Frame|First test|Last close|Bars|Tested bars',
      result.series.map((s) =>
        api.row(
          api.esc(s.symbol),
          api.esc(s.frame),
          s.first ? api.stamp(s.first) : '—',
          api.stamp(s.until),
          count(s.bars),
          count(s.tested),
        ),
      ),
      'No matching historical series.',
    );
  }

  function renderRanking(result) {
    const rows = result.agents.map((agent) => {
      const matches = (t) => t.agent === agent;
      return {
        agent,
        h: stats.metrics(result.history.filter(matches)),
        p: stats.metrics(result.paper.filter(matches)),
      };
    });
    rows.sort((a, b) => (b.h.avg ?? -Infinity) - (a.h.avg ?? -Infinity) || b.p.count - a.p.count);
    const values = rows.map(({ agent, h, p }) =>
      api.row(
        `<button data-agent="${api.esc(agent)}" aria-pressed="${filters.agent === agent}">${api.cap(agent)}</button>`,
        count(h.count),
        painted(h.avg),
        win(h.win),
        factor(h.factor),
        painted(h.worst),
        p.count,
        painted(p.avg),
        win(p.win),
        p.count ? api.pnl(p.dollars) : '—',
      ),
    );
    api.$('lab-ranking').innerHTML = api.table(
      'Strategy|Historical|Avg return|Win rate|Profit factor|Worst trade|Paper|Avg return|Win rate|Paper P&L',
      values,
      'No matching strategies.',
    );
  }
  function renderMatrix(result) {
    const axis = api.$('lab-axis').value || 'frame';
    const source = api.$('lab-source').value;
    const paper = ['paper', 'forward'].includes(source);
    const trades = result[source] || result.history;
    const values =
      axis === 'condition'
        ? filters.condition
          ? [filters.condition]
          : [
              'Rising',
              'Range',
              'Falling',
              ...(trades.some((t) => t.condition === 'Unknown') ? ['Unknown'] : []),
            ]
        : unique(result.catalog.map((x) => x[axis]));
    if (axis === 'frame') values.sort((a, b) => frames.indexOf(a) - frames.indexOf(b));
    const columns = axis === 'symbol' ? result.agents : values;
    const rows = axis === 'symbol' ? values : result.agents;
    const renderCell = (agent, label) => {
      const m = stats.metrics(trades.filter((t) => t.agent === agent && t[axis] === label));
      if (!m.count) return '<td class="muted">—</td>';
      const tint = m.avg > 0 ? '85 189 165' : '240 138 152';
      const opacity = Math.min(0.32, 0.07 + 40 * Math.abs(m.avg));
      return `<td><button class="lab-cell" data-agent="${api.esc(agent)}" data-axis="${axis}" data-value="${api.esc(label)}"
        style="background:rgb(${tint} / ${opacity})" title="${api.esc(agent)} · ${api.esc(label)} · ${win(m.win)} wins">
        ${painted(m.avg)}<small>${m.count} trade${m.count === 1 ? '' : 's'}</small></button></td>`;
    };
    const area = api.$('lab-matrix');
    area.innerHTML = trades.length
      ? `<div class="scroll"><table><thead><tr><th>${axis === 'symbol' ? 'Instrument' : 'Strategy'}</th>
      ${columns.map((label) => `<th>${api.esc(name(axis === 'symbol' ? 'agent' : axis, label))}</th>`).join('')}</tr></thead>
      <tbody>${rows.map((label) => `<tr><td>${api.cap(label)}</td>${columns.map((col) => (axis === 'symbol' ? renderCell(col, label) : renderCell(label, col))).join('')}</tr>`).join('')}</tbody></table></div>`
      : `<p class="empty">No ${paper ? 'paper exits' : 'completed tests'} for these filters.</p>`;
  }
  function renderEvidence(result) {
    const { history, paper, days } = data.limits;
    const metric = (title, n, minimum, avg) => `<span><small>${title}</small><b>${n} / ${minimum}</b>
      <progress max="${minimum}" value="${Math.min(n, minimum)}" aria-label="${title}"></progress>
      <small>${avg}</small></span>`;
    const cards = result.cells.map(
      (cell, i) => `<button class="evidence-card" data-cell="${i}">
      <span class="row"><b>${api.esc(cell.symbol)} · ${api.esc(cell.frame)}</b><span class="pill ${evidenceClass(cell)}">${frozen(cell.frame) ? 'Entries frozen' : evidenceLabel(cell)}</span></span>
      <strong>${api.cap(cell.agent)} · ${api.esc(cell.condition)}</strong>
      <span class="evidence-metrics">
       ${metric('Historical', cell.h.count, history, pct(cell.h.avg))}
       ${metric('Paper', cell.p.count, paper, pct(cell.p.avg))}
       ${metric('Entry days', cell.p.days, days, 'UTC')}
      </span>
    </button>`,
    );
    api.$('lab-evidence').innerHTML =
      `<div class="row"><h2>Evidence review</h2><small>${cards.length} exact setups</small></div>
      <p class="detail">Each setup needs ${history} historical trades and ${paper} paper trades over ${days} UTC entry days.</p>
      <div class="evidence-list">${cards.join('') || '<p class="empty">No classified exits in this selection.</p>'}</div>`;
  }

  function renderRecords(result) {
    const source = api.$('lab-log').value;
    const records = result[source] || result.paper;
    const sorted = records;
    page = Math.min(page, Math.max(0, Math.ceil(records.length / pageSize) - 1));
    const start = page * pageSize;
    const visible = sorted.slice(start, start + pageSize);
    api.$('lab-prev').disabled = page === 0;
    api.$('lab-next').disabled = start + pageSize >= sorted.length;
    api.$('lab-page').textContent = sorted.length
      ? `${start + 1}–${Math.min(start + pageSize, sorted.length)} of ${sorted.length}`
      : '0 trades';
    if (!visible.length) {
      api.$('lab-records').innerHTML =
        '<p class="empty">No trade records match the current filters.</p>';
      return;
    }
    const head =
      'Instrument|Frame|Strategy|Condition|Opened|Closed|Entry|Exit|Net return|Paper P&L|Exit reason|Entry cost check';
    api.$('lab-records').innerHTML = api.table(
      head,
      visible.map((trade) =>
        api.row(
          api.esc(trade.symbol),
          api.esc(trade.frame),
          api.esc(trade.agent) + (trade.side === -1 ? ' · Short' : ' · Long'),
          api.esc(trade.condition) +
            (trade.inferred
              ? ' <small title="Reconstructed from pre-entry candles">· inferred</small>'
              : ''),
          api.stamp(trade.entryTime),
          trade.exitTime ? api.stamp(trade.exitTime) : 'Open',
          api.price(trade.entry),
          api.price(trade.exit),
          painted(trade.net),
          Number.isFinite(trade.pnl) ? api.pnl(trade.pnl) : '—',
          api.esc(trade.reason || 'Open'),
          trade.check
            ? `${trade.check.room.toFixed(2)} / ${trade.check.minimum.toFixed(2)} bp`
            : Number.isFinite(trade.pnl)
              ? 'Prior rules'
              : source === 'history'
                ? 'Passed'
                : 'Original',
        ),
      ),
      'No matching records.',
    );
  }

  let selected;
  function render() {
    if (!data) return;
    renderFilters();
    selected = stats.select(data, filters);
    experiments?.draw(selected, filters, state, markets);
    renderSummary(selected);
    renderRanking(selected);
    renderMatrix(selected);
    renderEvidence(selected);
    renderRecords(selected);
  }
  function apply(changes) {
    Object.assign(filters, changes);
    page = 0;
    render();
  }
  function init() {
    for (const k of Object.keys(all)) {
      api.$('lab-' + k).onchange = (event) => {
        const value = event.target.value;
        apply(k === 'group' ? { group: value, symbol: '', agent: '', frame: '' } : { [k]: value });
      };
    }
    api.$('lab-source').onchange = api.$('lab-axis').onchange = () => renderMatrix(selected);
    api.$('lab-log').onchange = () => {
      page = 0;
      renderRecords(selected);
    };
    api.$('lab-reset').onclick = () => resetFilters();
    api.$('lab-gold').onclick = () => resetFilters(true);
    api.$('lab-m1').onclick = () =>
      apply({ group: 'Crypto', symbol: '', frame: 'M1', condition: '', agent: '' });
    api.$('lab-ranking').addEventListener('click', (event) => {
      const button = event.target.closest('[data-agent]');
      if (button) apply({ agent: button.dataset.agent === filters.agent ? '' : button.dataset.agent });
    });
    api.$('lab-matrix').addEventListener('click', (event) => {
      const d = event.target.closest('[data-axis]')?.dataset;
      if (d) apply({ agent: d.agent, [d.axis]: d.value });
    });
    api.$('lab-evidence').addEventListener('click', (event) => {
      const id = event.target.closest('[data-cell]')?.dataset.cell;
      const cell = selected.cells[id];
      if (cell)
        apply({ symbol: cell.symbol, frame: cell.frame, agent: cell.agent, condition: cell.condition });
    });
    api.$('lab-prev').onclick = () => {
      page = Math.max(0, page - 1);
      renderRecords(selected);
    };
    api.$('lab-next').onclick = () => {
      page++;
      renderRecords(selected);
    };
  }

  function create(callbackApi) {
    api = callbackApi;
    experiments = window.experimentUI?.create(api);
    filters =
      window.location?.hash === '#review-m1'
        ? { group: 'Crypto', symbol: '', frame: 'M1', condition: '', agent: '' }
        : { group: 'Metals', symbol: 'XAUUSD', frame: '', condition: '', agent: '' };
    init();
    return {
      inspectTests(group, symbol, frame) {
        apply({ group, symbol, frame, agent: '', condition: '' });
        api.$('exp-live').onclick();
      },
      health(crypto, error, marketSnapshot) {
        const books = [crypto, marketSnapshot?.data?.book];
        const issues = [];
        const ended = books.every((b) => b?.done);
        books.forEach((b, i) => {
          const title = i ? 'Markets' : 'Crypto';
          if (i ? marketSnapshot?.error : error) issues.push(`${title} snapshot unavailable.`);
          else if (!b) issues.push(`Waiting for ${title} data.`);
          else if (!b.done && (api.now() - b.at > 150 || b.at > api.now() + 10 || api.now() >= b.end))
            issues.push(`${title} results may be stale.`);
        });
        if (data?.mismatch) issues.push('Excluded invalid, repeated or mismatched historical data.');
        if (!data?.series.length) issues.push('Historical results unavailable.');
        const label = ended ? 'Final' : issues.length ? 'Partial' : 'Updated';
        api.$('health').innerHTML = `<b class="${issues.length ? 'warn' : 'up'}">${label}</b>`;
        api.$('age').textContent = books.every(Boolean)
          ? api.stamp(Math.min(...books.map((b) => b.at)))
          : '';
        api.$('warning').hidden = !issues.length;
        api.$('warning').textContent = issues.join(' ');
      },
      draw(snapshotState, marketSnapshot) {
        if (state !== snapshotState || markets !== marketSnapshot || !data) {
          state = snapshotState;
          markets = marketSnapshot;
          data = stats.dataset(window.backtestData, state, markets);
          const scrollers = [
            'lab-evidence',
            'lab-matrix',
            'lab-ranking',
            'lab-periods',
            'lab-records',
            'exp-output',
            'exp-detail',
            'forward-readings',
            'forward-holdings',
            'forward-log',
          ];
          const scroll = scrollers
            .map((id) => api.$(id)?.querySelector('.evidence-list, .scroll'))
            .map((el) => [el?.scrollLeft || 0, el?.scrollTop || 0]);
          render();
          scrollers.forEach((id, i) => {
            const el = api.$(id)?.querySelector('.evidence-list, .scroll');
            if (el) [el.scrollLeft, el.scrollTop] = scroll[i];
          });
        }
        api.$('deadline').textContent = 'Paper trial · Local time';
        api.$('costs').textContent =
          'Historical tests and paper results are separate · Simulated costs included';
      },
    };
  }

  return { create };
})();
