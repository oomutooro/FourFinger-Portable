'use strict';

window.flowUI = (() => {
  let data,
    pinned = null,
    timer = null,
    stage = 'lead';
  const stages = ['research', 'signals', 'strategy', 'risk', 'execution', 'lead'];
  const scans = () => data?.book.scans || [];
  const index = () =>
    pinned == null
      ? scans().length - 1
      : Math.max(
          0,
          scans().findIndex((s) => s.at === pinned),
        );
  const metrics = (s) => ({
    research: `${s.fresh}/${s.total} fresh quotes`,
    signals: `${s.available} series ready`,
    strategy: `${s.checks} new checks`,
    risk: `${s.blocked} blocked`,
    execution: `${s.opened} in · ${s.exits} out`,
    lead: `${s.held} positions`,
  });
  const words = {
    research:
      'Reads the instruments that returned a fresh bid and ask. Closed or stale feeds cannot open a position.',
    signals:
      'Matches quotes to completed candles for each instrument and timeframe. Only a new close triggers an entry check.',
    strategy:
      'Tests all four rule sets. The figures below count setups where all three conditions passed in this scan.',
    risk: 'Checks price movement, session hours, spread, exposure and the loss limits before a simulated entry.',
    execution:
      'Records simulated buys at the ask and sales at the bid, including adverse slippage. No broker is connected.',
    lead: 'Summarizes the scan and the current portfolio limits. The six stages describe the rules running inside the paper worker.',
  };
  function network(s) {
    const text = metrics(s);
    const active = [
      s.fresh,
      s.available,
      s.checks,
      s.opened + s.blocked + s.exits,
      s.opened + s.exits,
      s.held,
    ];
    const edges = [
      ['M 16 50 C 20 50 21 25 36 25', 1],
      ['M 36 25 H 64', 2],
      ['M 64 25 C 79 25 76 50 84 50', 3],
      ['M 84 50 C 78 50 80 77 63 77', 4],
      ['M 63 77 H 36', 5],
      ['M 36 77 C 20 77 24 50 16 50', 0],
    ];
    const paths = edges
      .map(([d, i]) => `<path d="${d}" class="${active[i] ? 'running' : ''}"/>`)
      .join('');
    $('network-map').innerHTML =
      `<svg class="paths" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
      ${paths}<path class="inner" d="M36 25 L63 77 M36 77 L64 25 M16 50 H84"/></svg>
      <div class="hub"><b>${s.opened + s.blocked}</b><small>Entry setups</small></div>` +
      stages
        .map(
          (key, i) => `<button class="node n${i}" data-stage="${key}" aria-pressed="${key === stage}">
        <span><i class="dot"></i>${cap(key)}</span><small>${text[key]}</small></button>`,
        )
        .join('');
  }
  function details(s) {
    const capPct = 100 * (s.exposureCap ?? 0.05);
    const setups = s.opened + s.blocked;
    const rows = {
      research: [
        ['Watchlist', s.total],
        ['Fresh', s.fresh],
        ['Closed or missing', s.total - s.fresh],
      ],
      signals: [
        ['Ready series', s.available],
        ['New bar evaluations', s.checks / Object.keys(s.counts).length],
        ['Timeframes', Object.keys(data.frames).join(' · ')],
      ],
      strategy: Object.entries(s.counts),
      risk: [
        ['Gate', esc(s.gate)],
        ['Entry setups', setups],
        ['Blocked', s.blocked],
        ['Accepted', s.opened],
      ],
      execution: [
        ['Simulated entries', s.opened],
        ['Simulated exits', s.exits],
        ['Open after scan', s.held],
      ],
      lead: [
        ['Equity', money(s.nav)],
        ['Net P&L', pnl(s.nav - 10000)],
        ['Allocated at entry', money(s.exposure)],
        ['Risk state', esc(s.gate)],
      ],
    };
    $('stage-detail').innerHTML =
      `<span class="pill">Stage ${stages.indexOf(stage) + 1} / 6</span><h2>${cap(stage)}</h2>
      <p>${words[stage]}</p>${rows[stage].map(([name, v]) => `<div class="row stat"><span>${esc(name)}</span><b>${v}</b></div>`).join('')}
      <div class="meter-key row"><small>Entry exposure / maximum</small><small>${((100 * s.exposure) / s.nav).toFixed(2)}% / ${capPct}%</small></div>
      <progress aria-label="Exposure at entry" value="${Math.min(capPct, (100 * s.exposure) / s.nav)}" max="${capPct}"></progress>
      <p class="note">${s.checks ? `${s.checks} strategy checks produced ${setups} complete setups.` : 'No new closed bars were evaluated. Position checks continue on fresh quotes.'}</p>`;
  }
  function decisions(s) {
    const all = $('log-mode').value === 'all';
    const events = data.book.events
      .filter((e) => all || e.at === s.at)
      .slice(-60)
      .reverse();
    const rows = events.map((e) =>
      row(
        stamp(e.at),
        esc(e.s),
        esc(e.f),
        esc(e.agent),
        `<span class="pill ${{ buy: 'good', skip: 'block', sell: 'exit' }[e.kind]}">${window.tradeLabel(e)}</span>`,
        esc(e.reason),
        e.fill ? e.fill.toFixed(6) : '—',
        e.kind === 'sell' ? pnl(e.pnl) : '—',
      ),
    );
    $('flow-events').innerHTML = table(
      'Time|Symbol|Period|Strategy|Decision|Reason|Fill|Realized',
      rows,
      all
        ? 'No decisions recorded yet.'
        : 'No entries, blocks or exits in this scan. Select Recent decisions to see previous activity.',
    );
  }
  function renderScan() {
    const list = scans(),
      i = index(),
      s = list[i];
    if (!s) {
      $('network-map').innerHTML = empty('Waiting for the first recorded scan.');
      return;
    }
    $('current-scan').setAttribute('aria-pressed', String(pinned == null));
    $('flow-time').textContent = (pinned == null ? 'Latest · ' : 'Replay · ') + stamp(s.at);
    $('flow-count').textContent = `Scan ${i + 1} of ${list.length}`;
    $('scan-index').max = list.length - 1;
    $('scan-index').value = i;
    $('prior-scan').disabled = i === 0;
    $('next-scan').disabled = i === list.length - 1;
    $('play-scans').disabled = list.length < 2;
    $('flow-range').innerHTML =
      `<span>${time(list[0].at)}</span><span>New strategy checks per scan</span><span>${time(list.at(-1).at)}</span>`;
    const top = Math.max(...list.map((q) => q.checks), 1);
    $('scan-bars').innerHTML = list
      .map(
        (
          q,
          k,
        ) => `<button data-scan="${k}" style="height:${Math.max(9, (100 * q.checks) / top)}%" aria-pressed="${k === i}"
      title="${time(q.at)} · ${q.checks} checks" aria-label="${time(q.at)} · ${q.checks} checks"></button>`,
      )
      .join('');
    network(s);
    details(s);
    decisions(s);
  }
  function stop() {
    if (timer !== null) clearInterval(timer);
    timer = null;
    $('play-scans').textContent = 'Replay';
  }
  function select(i) {
    stop();
    pinned = i === null ? null : (scans()[i]?.at ?? null);
    renderScan();
  }
  function init() {
    $('prior-scan').onclick = () => select(index() - 1);
    $('next-scan').onclick = () => select(index() + 1);
    $('current-scan').onclick = () => select(null);
    $('scan-index').oninput = (e) => select(Number(e.target.value));
    $('log-mode').onchange = renderScan;
    $('scan-bars').addEventListener('click', (e) => {
      const button = e.target.closest('[data-scan]');
      if (button) select(Number(button.dataset.scan));
    });
    $('network-map').addEventListener('click', (e) => {
      const node = e.target.closest('[data-stage]');
      if (!node) return;
      stage = node.dataset.stage;
      renderScan();
      $('network-map').querySelector('[aria-pressed="true"]')?.focus({ preventScroll: true });
    });
    $('play-scans').onclick = () => {
      if (timer !== null) return stop();
      if (scans().length < 2) return;
      if (index() === scans().length - 1) select(0);
      $('play-scans').textContent = 'Pause';
      timer = setInterval(() => {
        const next = scans()[index() + 1];
        if (!next) return select(null);
        pinned = next.at;
        renderScan();
        if (index() === scans().length - 1) select(null);
      }, 2000);
    };
  }
  function draw(d) {
    data = d;
    renderScan();
  }
  return { init, draw, stop };
})();
