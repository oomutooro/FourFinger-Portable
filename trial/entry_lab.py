"""Read-only forecast diagnostics. All choices are fixed at the entry observation."""

from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from statistics import fmean

from portfolio import FRAMES

HORIZONS = (1, 3, 6, 12)
EAT = timezone(timedelta(hours=3))


def day(ts):
    return datetime.fromtimestamp(ts, EAT).date().isoformat()


def expected_moves(rows, side, step):
    """Continuation proxy in bp after past candles pointing in the proposed direction."""
    sample = rows[-60:]
    estimates = {}
    for h in HORIZONS:
        moves = [
            side * (sample[i + h][4] / r[4] - 1) * 10000
            for i, r in enumerate(sample[:-h])
            if side * (r[4] - r[1]) > 0 and sample[i + h][0] - r[0] == step * h
        ]
        if len(moves) >= 10:
            estimates[str(h)] = fmean(moves)
    return estimates


def choose_exit(estimates, cost):
    if not estimates:
        return 0
    best = max(estimates, key=lambda h: (estimates[h], -int(h)))
    return int(best) if estimates[best] > cost else 0


def levels(rows, price):
    """Confirmed five-bar pivots plus prior 20-bar channel. Never invent a target."""
    prior = rows[-21:-1]
    highs = [max(r[2] for r in prior)]
    lows = [min(r[3] for r in prior)]
    for i in range(max(2, len(rows) - 50), len(rows) - 2):
        window = rows[i - 2:i + 3]
        if rows[i][2] == max(r[2] for r in window):
            highs.append(rows[i][2])
        if rows[i][3] == min(r[3] for r in window):
            lows.append(rows[i][3])
    return {
        "support": max((v for v in lows if v <= price), default=None),
        "resistance": min((v for v in highs if v >= price), default=None),
        "channel": "Above range" if price > highs[0] else "Below range" if price < lows[0] else "Inside",
    }


def plan(rows, step, call, quote, cost):
    price = (quote.bid + quote.ask) / 2
    side = call["predictions"]["lower"]
    moves = expected_moves(rows, side, step) if side else {}
    h = choose_exit(moves, cost)
    zones = levels(rows, price)
    barrier = zones["resistance" if side > 0 else "support"]
    room = abs(barrier / price - 1) * 10000 if barrier is not None else None
    if not side:
        reason = "No lower vote"
    elif not moves:
        reason = "Insufficient history"
    elif not h:
        reason = "Costs exceed estimate"
    elif -side in call["votes"].values():
        reason = "Opposing strategy"
    elif room is not None and room < moves[str(h)]:
        reason = "Level in path"
    else:
        reason = "Test"
    return dict(**zones, moves=moves, cost=cost, horizon=h, side=side, reason=reason)


def record(target, key, net):
    item = target.setdefault(key, {"n": 0, "wins": 0, "net": 0.0})
    item["n"] += 1
    item["wins"] += int(net > 0)
    item["net"] += net


def observe(series, rows, quote, now, result, crypto):
    """Compare only complete, matched 12-bar windows. No new account positions."""
    end = series["end"]
    lab = series.setdefault("lab", {"pending": [], "scores": {}, "days": {}, "gaps": 0})
    if lab.get("end", 0) >= end:
        return
    step = FRAMES[series["frame"]] * 60
    timely = end <= quote.at <= now <= end + (45 if crypto else 90)
    if not timely or lab.get("end", end - step) != end - step:
        lab["gaps"] += len(lab["pending"])
        lab["pending"] = []
    lab["end"] = end
    if not timely:
        lab["last"] = {"reason": "Late quote"}
        return
    symbol = series["symbol"]
    remaining = []
    for p in lab["pending"]:
        age = (end - p["end"]) // step
        if age in HORIZONS:
            entry = type(quote)(**p["entry"])
            p["net"][str(age)] = result(symbol, p["side"], entry, quote)[1]
        if age < 12:
            remaining.append(p)
            continue
        for h, net in p["net"].items():
            record(lab["scores"], h, net)
        chosen = p["net"].get(str(p["horizon"]), 0.0)
        accepted = p["reason"] == "Test"
        record(lab["scores"], "dynamic", chosen if accepted else 0.0)
        daily = lab["days"].setdefault(day(now), {})
        record(daily, "baseline", p["net"]["1"])
        if accepted:
            record(lab["scores"], "accepted", chosen)
            record(lab["scores"], "sameEntry", p["net"]["1"])
            record(lab["scores"], "pairedExit", chosen)
            record(daily, "accepted", chosen)
        else:
            record(daily, "skipped", p["net"].get(str(p["horizon"]), p["net"]["1"]))
    lab["pending"] = remaining
    call = series["review"]["last"]
    side = call["predictions"]["lower"]
    cost = -100 * result(symbol, side or 1, quote, quote)[1]
    choice = plan(rows, step, call, quote, cost)
    lab["last"] = choice
    if side:
        remaining.append({
            "entry": vars(quote), "end": end, "net": {}, "side": side,
            "horizon": choice["horizon"], "reason": choice["reason"],
        })


def closed_trades(primary, crypto):
    for frame, account in (primary["books"] if crypto else {"": primary}).items():
        for p in account.get("closed", []):
            if p["exit_time"] <= primary["at"]:
                yield dict(p, frame=p.get("frame", frame))


def ranks(trades):
    groups = defaultdict(list)
    for p in trades:
        groups[p["symbol"], p["frame"], p["agent"]].append(p)
    output = []
    for (symbol, frame, name), group in groups.items():
        net = sum(p["pnl"] for p in group)
        capital = sum(p.get("cost", p.get("size", 0)) for p in group)
        days = len({day(p["entry_time"]) for p in group})
        output.append({
            "symbol": symbol, "frame": frame, "name": name, "n": len(group), "days": days,
            "wins": sum(p["pnl"] > 0 for p in group), "net": net,
            "bp": net * 10000 / capital if capital else None,
            "ready": bool(capital and len(group) >= 10 and days >= 3),
        })
    return sorted(output, key=lambda x: (x["symbol"], x["frame"], not x["ready"], -(x["bp"] or 0)))


def daily_report(primary, book, crypto, folder):
    source = "Crypto" if crypto else "Markets"
    trades = list(closed_trades(primary, crypto))
    now = primary["at"]
    today = day(now)
    folder.mkdir(exist_ok=True, parents=True)
    for date in sorted({today, *(p.name[:10] for p in folder.glob(f"????-??-??-{source}.md")
                                if p.name[:10] < today), *(day(p["exit_time"]) for p in trades), *(
        d for s in book["series"].values() for d in s.get("lab", {}).get("days", {})
    )}):
        path = folder / f"{date}-{source}.md"
        if date != today and path.exists() and "In progress" not in path.read_text("utf8")[:150]:
            continue
        closed = [p for p in trades if day(p["exit_time"]) == date]
        wins = sum(p["pnl"] > 0 for p in closed)
        losses = sum(p["pnl"] < 0 for p in closed)
        net = sum(p["pnl"] for p in closed)
        status = "In progress" if date == today and not primary["done"] else "Closed"
        lines = [f"# {source} · {date} · {status}", "",
                 f"Generated {datetime.fromtimestamp(now, EAT):%Y-%m-%d %H:%M} EAT.",
                 (f"Main paper exits {len(closed)} · Wins {wins} · Losses {losses} · "
                  f"Flat {len(closed)-wins-losses} · Net USD {net:+.3f}"), "",
                 "## Main strategies by instrument and timeframe", "",
                 "| Instrument | Frame | Strategy | Exits | Wins | Net USD | Return bp |",
                 "|---|---|---|---:|---:|---:|---:|"]
        for r in ranks(closed):
            bp = "—" if r["bp"] is None else f"{r['bp']:.2f}"
            lines.append(f"| {r['symbol']} | {r['frame']} | {r['name']} | {r['n']} | "
                         f"{r['wins']} | {r['net']:+.3f} | {bp} |")
        lines.extend(["", "## Exit reasons", ""])
        for reason, count in Counter(p["exit_reason"] for p in closed).most_common():
            total = sum(p["pnl"] for p in closed if p["exit_reason"] == reason)
            lines.append(f"- {reason} · {count} exits · USD {total:+.3f}")
        lines.extend(["", "## Separate forecast tests", "",
                      "Counted when all 12 bars complete. Windows overlap. Excluded from main returns.",
                      "Skipped calls use the chosen horizon, or one bar if none qualified.", ""])
        for key in ("baseline", "accepted", "skipped"):
            values = [s.get("lab", {}).get("days", {}).get(date, {}).get(key, {})
                      for s in book["series"].values()]
            n = sum(v.get("n", 0) for v in values)
            positive = sum(v.get("wins", 0) for v in values)
            total = sum(v.get("net", 0) for v in values)
            lines.append(f"- {key.title()} · {n} windows · {positive} profitable · USD {total:+.3f}")
        lines.extend(["", "## Review", ""])
        if closed:
            worst = min(closed, key=lambda p: p["pnl"])
            lines.append(f"Lowest result was {worst['symbol']} {worst['frame']} "
                         f"{worst['agent']} at USD {worst['pnl']:+.3f} ({worst['exit_reason']}). "
                         "Check repeat losses across days before changing a rule.")
        else:
            lines.append("No main trades closed during this period.")
        temp = path.with_suffix(".md.tmp")
        temp.write_text("\n".join(lines) + "\n", encoding="utf8")
        temp.replace(path)
    return ranks(trades)
