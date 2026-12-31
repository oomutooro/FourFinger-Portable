'use strict';

window.strategyStats = (() => {
  const minimum = { history: 30, paper: 10, days: 3 };
  const strategies = {
    markets: ['Pullback', 'MACD', 'Range reversal', 'Squeeze'],
    crypto: ['trend', 'bounce', 'breakout'],
  };
  const key = (symbol, frame) => `${symbol}/${frame}`;

  function dataset(report, crypto, markets) {
    const history = [],
      baseline = [],
      paper = [],
      open = [],
      unfinished = [],
      catalog = new Map(),
      labels = new Map();
    let mismatch = false;
    const series = [];
    const closedIds = new Set();
    for (const data of report?.version === 1 && Array.isArray(report.series) ? report.series : []) {
      if (!data || !Array.isArray(data.trades) || !Array.isArray(data.unfinished)) {
        mismatch = true;
        continue;
      }
      const { symbol, frame, group, start, until } = data;
      const trial = group === 'Crypto' ? crypto : markets?.book;
      const id = key(symbol, frame);
      if ((trial && trial.start !== start) || !(until <= start) || catalog.has(id)) {
        mismatch = true;
        continue;
      }
      const meta = { symbol, frame, group };
      catalog.set(id, meta);
      labels.set(id, data.labels);
      series.push(data);
      function addHistory(trades, target) {
        const entries = new Set();
        for (const trade of trades) {
          if (!Array.isArray(trade)) {
            mismatch = true;
            continue;
          }
          const [agent, condition, entryTime, exitTime, net, reason, entry, exit] = trade;
          const tradeKey = key(agent, entryTime);
          if (
            entries.has(tradeKey) ||
            !Number.isFinite(net) ||
            !(entryTime > 0 && entryTime < exitTime && exitTime <= until)
          ) {
            mismatch = true;
            continue;
          }
          entries.add(tradeKey);
          target.push({ ...meta, agent, condition, entryTime, exitTime, net, reason, entry, exit });
        }
      }
      addHistory(data.trades, history);
      if (Array.isArray(data.baseline)) addHistory(data.baseline, baseline);
      for (const [agent, condition] of data.unfinished.filter(Array.isArray))
        unfinished.push({ ...meta, agent, condition });
    }
    function addMarket(symbol, frame, group) {
      catalog.set(key(symbol, frame), { symbol, frame, group });
    }
    function addTrade(p, frame, group, closed) {
      const symbol = p.symbol;
      const reconstructed = labels.get(key(symbol, frame))?.[p.entry_time];
      const condition = p.condition || reconstructed || 'Unknown';
      const details = {
        symbol,
        side: p.side === -1 ? -1 : 1,
        frame,
        group,
        agent: p.agent,
        entryTime: p.entry_time,
        entry: p.entry,
        screened: !report?.screen || p.cost_screen === report.screen,
        check: p.entry_check,
        condition,
        inferred: !!(!p.condition && reconstructed && condition !== 'Unknown'),
      };
      if (!closed) {
        open.push(details);
        return;
      }
      const cost = group === 'Crypto' ? p.cost : p.size;
      const book = group === 'Crypto' ? crypto : markets.book;
      const id = [symbol, frame, p.agent, p.entry_time].join('/');
      if (
        closedIds.has(id) ||
        !(book.start <= p.entry_time && p.entry_time <= p.exit_time && p.exit_time <= book.at) ||
        !Number.isFinite(cost) ||
        cost <= 0 ||
        !Number.isFinite(p.pnl) ||
        !Number.isFinite(p.exit_time)
      )
        return;
      closedIds.add(id);
      // Reverse the crypto worker's simulated slippage to isolate the underlying price move.
      const slip = crypto?.monitor?.slip ?? 0.0005;
      const side = details.side;
      const gross =
        group === 'Crypto'
          ? side * p.qty * (p.exit / (1 - side * slip) - p.entry / (1 + side * slip))
          : null;
      paper.push({
        ...details,
        exit: p.exit,
        exitTime: p.exit_time,
        reason: p.exit_reason,
        net: p.pnl / cost,
        pnl: p.pnl,
        gross,
      });
    }
    if (markets) {
      for (const [symbol, d] of Object.entries(markets.assets))
        for (const frame of Object.keys(markets.frames)) addMarket(symbol, frame, d.group);
      const add = (p, closed) =>
        addTrade(p, p.frame, markets.assets[p.symbol]?.group || 'Other', closed);
      markets.book.closed.forEach((p) => add(p, true));
      Object.values(markets.book.pos).forEach((p) => add(p, false));
    }
    for (const [frame, b] of Object.entries(crypto?.books || {})) {
      for (const symbol of crypto.monitor?.coins || Object.keys(b.seen))
        addMarket(symbol, frame, 'Crypto');
      b.closed.forEach((p) => addTrade(p, frame, 'Crypto', true));
      Object.values(b.pos).forEach((p) => addTrade(p, frame, 'Crypto', false));
    }
    const recent = (a, b) => b.exitTime - a.exitTime;
    const limits = crypto?.evidence_minimum || minimum;
    return {
      catalog: [...catalog.values()],
      history: history.sort(recent),
      baseline: baseline.sort(recent),
      screen: report?.screen,
      paper: paper.sort(recent),
      open,
      unfinished,
      series,
      mismatch,
      limits,
    };
  }

  function metrics(trades) {
    const count = trades.length;
    let wins = 0,
      gains = 0,
      losses = 0,
      dollars = 0,
      worst = Infinity;
    const days = new Set();
    for (const t of trades) {
      if (t.net > 0) {
        wins++;
        gains += t.net;
      } else losses -= t.net;
      worst = Math.min(worst, t.net);
      dollars += t.pnl || 0;
      days.add(Math.floor(t.entryTime / 86400));
    }
    return {
      count,
      days: days.size,
      avg: count ? (gains - losses) / count : null,
      win: count ? wins / count : null,
      factor: losses ? gains / losses : gains ? Infinity : null,
      worst: count ? worst : null,
      dollars,
    };
  }
  function byMatch(data, minimum) {
    // Always apply the evidence screen to individual cases, never to a pooled average.
    const cells = new Map();
    for (const source of ['paper', 'history']) {
      for (const trade of data[source]) {
        if (trade.side === -1) continue;
        const { agent, frame, symbol, condition } = trade;
        if (!['Rising', 'Falling', 'Range'].includes(condition)) continue;
        const id = [agent, frame, symbol, condition].join('/');
        if (!cells.has(id)) cells.set(id, { agent, frame, symbol, condition, paper: [], history: [] });
        cells.get(id)[source].push(trade);
      }
    }
    return [...cells.values()]
      .map((cell) => {
        const h = metrics(cell.history),
          p = metrics(cell.paper);
        const enough = h.count >= minimum.history && p.count >= minimum.paper && p.days >= minimum.days;
        const positive = enough && h.avg > 0 && p.avg > 0;
        const progress =
          Math.min(1, h.count / minimum.history) +
          Math.min(1, p.count / minimum.paper) +
          Math.min(1, p.days / minimum.days);
        return { ...cell, h, p, enough, positive, progress };
      })
      .sort(
        (a, b) =>
          Number(b.positive) - Number(a.positive) ||
          b.progress - a.progress ||
          b.p.count - a.p.count ||
          b.h.count - a.h.count,
      );
  }
  function agentsFor(x) {
    if (x.group === 'Crypto') return strategies.crypto;
    return x.symbol === 'XAUUSD' ? [...strategies.markets, 'Gold EMA 5/8'] : strategies.markets;
  }
  function select(data, filters) {
    const accepts = (t, keys) => keys.every((k) => !filters[k] || filters[k] === t[k]);
    const dimensions = ['group', 'symbol', 'frame'];
    const catalog = data.catalog.filter((x) => accepts(x, dimensions));
    const result = { catalog, series: data.series.filter((x) => accepts(x, dimensions)) };
    for (const name of ['history', 'baseline', 'paper', 'open', 'unfinished'])
      result[name] = data[name].filter((t) => accepts(t, [...dimensions, 'agent', 'condition']));
    const applicable = [
      ...new Set(
        catalog.flatMap(agentsFor),
      ),
    ];
    result.available = applicable;
    result.agents = applicable.filter((a) => !filters.agent || filters.agent === a);
    result.forward = result.paper.filter((t) => t.screened);
    result.cells = byMatch({ history: result.history, paper: result.forward }, data.limits);
    return result;
  }
  return { dataset, metrics, select, minimum, strategies, agentsFor };
})();
