"""One USD paper portfolio for metals, major FX pairs and stock CFDs."""

from datetime import datetime
from math import isfinite
from typing import Any, NotRequired, TypedDict
from zoneinfo import ZoneInfo

import discipline
import sizing
import trade_plan
from conditions import condition
from entry_costs import MARKET_SLIP, VERSION, market_check
from market_rules import RULES, epoch

GROUPS = {
    "Metals": ["XAUUSD", "XAGUSD", "XPTUSD", "XPDUSD"],
    "Forex": ["EURUSD", "GBPUSD", "USDJPY", "USDCHF", "USDCAD", "AUDUSD", "NZDUSD"],
    "Asia-Pacific": [
        "AUS200",
        "JP225",
        "HK50",
        "EWTUSDT",
        "EWYUSDT",
        "HK0700USDT",
    ],
    "Europe": ["DE30", "FR40"],
    "Stock CFDs": [
        "AAPL",
        "MSFT",
        "NVDA",
        "AMZN",
        "GOOGL",
        "META",
        "TSLA",
        "AMD",
        "AVGO",
        "INTC",
        "NFLX",
        "JPM",
        "V",
        "WMT",
        "JNJ",
        "XOM",
        "KO",
        "MCD",
        "PFE",
    ],
}
ASSETS = {s: group for group, symbols in GROUPS.items() for s in symbols}
FRAMES = {"M5": 5, "M15": 15, "M30": 30, "H1": 60}
NY = ZoneInfo("America/New_York")
SLIP = MARKET_SLIP
START = 10000.0


class Book(TypedDict):
    sizing: NotRequired[dict[str, Any]]
    netReview: NotRequired[dict[str, Any]]
    policy: NotRequired[str]
    policyStart: NotRequired[int]
    policyBlocks: NotRequired[dict[str, int]]
    goldEMA: NotRequired[dict[str, Any]]
    start: int
    end: int
    at: int
    done: bool
    day: int
    base: float
    nav: float
    peak: float
    pause: bool
    halt: bool
    pos: dict[str, dict[str, Any]]
    closed: list[dict[str, Any]]
    seen: dict[str, int]
    events: list[dict[str, Any]]
    checks: int
    counts: dict[str, int]
    scans: list[dict[str, Any]]


def new_book(now: int, end: int) -> Book:
    return Book(
        start=now,
        end=end,
        at=now,
        done=False,
        day=now // 86400,
        base=START,
        nav=START,
        peak=START,
        pause=False,
        halt=False,
        pos={},
        closed=[],
        seen={},
        events=[],
        checks=0,
        counts={k: 0 for k in RULES},
        scans=[],
    )


def stock_session(now):
    dt = datetime.fromtimestamp(now, NY)
    # Regular hours and the scheduled holidays within this portable trial.
    return (
        dt.weekday() < 5
        and 570 <= dt.hour * 60 + dt.minute < 960
        and dt.date().isoformat() not in {"2026-12-25", "2027-01-01"}
    )


def quote_status(s, data, now) -> dict[str, Any]:
    try:
        if not data or data["symbol"] != s:
            return {"status": "Unavailable"}
        bid, ask = float(data["bid"]), float(data["ask"])
        ts = epoch(data["timestamp"])
        if not 0 < bid <= ask or not isfinite(ask) or ts > now + 3:
            return {"status": "Invalid quote"}
        if data.get("marketState") == "closed":
            status = "Closed"
        elif data.get("stale") is not False or not 0 <= now - ts <= 75:
            status = "Stale"
        elif data.get("marketState") != "open":
            status = "Unavailable"
        else:
            status = "Fresh"
        return {
            "status": status,
            "bid": bid,
            "ask": ask,
            "ts": ts,
            "mark": (bid + ask) / 2,
            "name": str(data.get("description") or s)[:60],
        }
    except (TypeError, ValueError, KeyError, OverflowError):
        return {"status": "Invalid quote"}


def usd_pnl(p, fill: float, bid: float, ask: float) -> float:
    result = p.get("side", 1) * p["qty"] * (fill - p["entry"])
    # For USD/JPY, USD/CHF and USD/CAD the P&L is in the quote currency.
    if p["symbol"].startswith("USD"):
        return result / (ask if result >= 0 else bid)
    return result


def equity(b):
    return START + sum(p["pnl"] for p in b["closed"]) + sum(p["pnl"] for p in b["pos"].values())


def risk(b):
    b["nav"] = equity(b)
    b["peak"] = max(b["nav"], b["peak"])
    b["halt"] |= b["nav"] <= 0.90 * b["peak"]
    b["pause"] |= b["nav"] <= 0.97 * b["base"]
    if b["halt"] or b["pause"]:
        for p in b["pos"].values():
            p["pending"] = True


def record(b, s, frame, strategy, kind, reason, **values):
    b["events"].append(
        dict(at=b["at"], s=s, f=frame, agent=strategy, kind=kind, reason=reason, **values)
    )
    b["events"] = b["events"][-400:]


def manage_positions(b, quotes, bars):
    exited = set()
    for s, p in b["pos"].items():
        q = quotes.get(s, {})
        if q.get("status") == "Fresh" and q["ts"] >= p["marked"]:
            side = p.get("side", 1)
            p.update(mark=q["ask"] if side < 0 else q["bid"], marked=q["ts"], ask=q["ask"])
            p["pnl"] = usd_pnl(p, p["mark"] * (1 - side * SLIP), q["bid"], q["ask"])
    risk(b)
    for s, p in list(b["pos"].items()):
        data = bars.get((s, p["frame"]))
        why = ""
        if b["done"]:
            why = "Trial ended at last ask" if p.get("side") == -1 else "Trial ended at last bid"
        elif quotes.get(s, {}).get("status") != "Fresh" or quotes[s]["ts"] < p["marked"]:
            continue
        side = p.get("side", 1)
        if side > 0 and p["mark"] <= p["stop"] or side < 0 and p["mark"] >= p["stop"]:
            why = "Stop"
        elif p.get("pending"):
            why = "Risk limit"
        elif side > 0 and p["mark"] >= p["target"] or side < 0 and p["mark"] <= p["target"]:
            why = "Target"
        elif not b["done"] and discipline.giveback(p, p["pnl"]):
            why = "Profit retracement"
        else:
            if data and data["end"] > p["entry_time"]:
                exit_rules = data.get("short_exits" if side < 0 else "exits", {})
                if exit_rules.get(p["agent"]):
                    why = "Strategy exit"
                if p["agent"] == discipline.GOLD_EMA:
                    _, bias = discipline.gold_cross(data, p["frame"], b["at"])
                    if bias == -side:
                        why = "EMA 5/8 reversal"
            if not why and b["at"] - p["entry_time"] >= 12 * FRAMES[p["frame"]] * 60:
                why = "Time limit"
        if not why:
            continue
        fill = p["mark"] * (1 - SLIP if side > 0 else 1 + SLIP)
        b["closed"].append(dict(**p, exit=fill, exit_time=b["at"], exit_reason=why))
        record(
            b,
            s,
            p["frame"],
            p["agent"],
            "sell" if side > 0 else "buy",
            why,
            fill=fill,
            pnl=p["pnl"],
            side=side,
            action="exit",
        )
        del b["pos"][s]
        exited.add(s)
    return exited


def try_entry(b, q, s, frame, agent, data, exited, side=1):
    bid, ask, nav = q["bid"], q["ask"], b["nav"]
    atr = data["atr"]
    if side > 0:
        entry = ask * (1 + SLIP)
        stop, target = entry - 2 * atr, entry + 3 * atr
        cost = entry - bid * (1 - SLIP)
    else:
        entry = bid * (1 - SLIP)
        stop, target = entry + 2 * atr, entry - 3 * atr
        cost = ask * (1 + SLIP) - entry
    if b["pause"] or b["halt"]:
        return "Risk limit"
    if s in b["pos"] or s in exited:
        return "Already held or just exited"
    if ASSETS[s] == "Stock CFDs" and not (
        stock_session(b["at"]) and stock_session(data["end"] - 1)
    ):
        return "Outside US session"
    if b["at"] - data["end"] > 90:
        return "Late scan"
    if side not in (-1, 1) or target <= 0:
        return "Invalid protective levels"
    if (side > 0 and not 0 < stop < bid) or (side < 0 and not 0 < ask < stop) or cost > atr * 0.5:
        check = market_check(bid, ask, data["close"], atr, short=side < 0)
        return "Spread and slippage too high" + (
            " · " + check["reason"] if not check["passed"] else ""
        )
    if abs(q["mark"] - data["close"]) > atr:
        return "Price moved beyond 1 ATR"
    costs = market_check(bid, ask, data["close"], atr, short=side < 0)
    if not costs["passed"]:
        return costs["reason"]
    # Preserve the original size as a same-fill comparison for the Scorecard.
    usd_base = s.startswith("USD")
    if side > 0:
        unit_risk = (entry - stop * (1 - SLIP)) / (stop if usd_base else entry)
    else:
        unit_risk = (stop * (1 + SLIP) - entry) / entry
    size = min(nav * 0.01, nav * 0.001 / unit_risk)
    proposal = None
    if b.get("policy") == discipline.VERSION:
        proposal, reason = sizing.propose(
            b, nav, b["closed"], b["at"], s, agent, side, entry, stop, size,
            groups=ASSETS, spread=ask - bid,
        )
        if proposal is None:
            return reason
        size, qty = proposal["size"], proposal["qty"]
    else:
        used = sum(p["size"] for p in b["pos"].values())
        group_used = sum(p["size"] for p in b["pos"].values() if ASSETS[p["symbol"]] == ASSETS[s])
        if used + size > nav * 0.05:
            return "Portfolio cap"
        if group_used + size > nav * 0.02:
            return "Asset class cap"
        qty = size if usd_base else size / entry
    p = {
        "symbol": s,
        "frame": frame,
        "agent": agent,
        "side": side,
        "entry_time": b["at"],
        "entry": entry,
        "qty": qty,
        "size": size,
        "stop": stop,
        "target": target,
        "mark": bid if side > 0 else ask,
        "ask": ask,
        "marked": q["ts"],
        "condition": condition([bar[4] for bar in data.get("candles", [])[-21:]]),
        "cost_screen": VERSION,
        "entry_check": costs,
    }
    p["pnl"] = usd_pnl(p, p["mark"] * (1 - side * SLIP), bid, ask)
    if proposal is not None:
        plan = trade_plan.calculate(
            data.get("candles", []), bid, ask, atr, side, ASSETS[s], usd_base=usd_base, qty=qty
        )
        reason = trade_plan.screen(b, plan, s, frame, agent, side)
        if reason:
            return reason
        p.update(policy=discipline.VERSION, initialRisk=plan["risk"], plan=plan, sizing=proposal)
    b["pos"][s] = p
    record(
        b,
        s,
        frame,
        agent,
        "buy" if side > 0 else "sell",
        "All conditions passed",
        fill=entry,
        stop=stop,
        target=target,
        side=side,
        action="entry",
    )
    risk(b)
    return ""


def advance(b, quotes, bars, now, finish=False):
    """Use only fresh, completed observations. Never replay missed entries."""
    if b["done"]:
        return 0
    if now // 86400 != b["day"]:
        b.update(day=now // 86400, base=b["nav"], pause=False)
    b.update(at=now, done=finish or now >= b["end"])
    valid = {}
    for (s, f), data in bars.items():
        step = FRAMES[f] * 60
        q = quotes.get(s, {})
        if (
            q.get("status") == "Fresh"
            and data["end"] == now // step * step
            and data["end"] <= q["ts"] <= now
            and now - q["ts"] <= 75
        ):
            valid[s, f] = data
    exited = manage_positions(b, quotes, valid)
    if b["done"]:
        return 0
    before = b["checks"]
    candidates = []
    protected = b.get("policy") == discipline.VERSION
    gold = b.setdefault("goldEMA", {"start": now, "checks": 0, "signals": 0, "blocks": {}}) if protected else None
    for (s, f), data in valid.items():
        key = s + ":" + f
        if b["seen"].get(key, 0) >= data["end"]:
            continue
        b["seen"][key] = data["end"]
        if gold is not None and s == "XAUUSD":
            gold["checks"] += 1
            cross, _ = discipline.gold_cross(data, f, now)
            if cross:
                gold["signals"] += 1
                q = quotes[s]
                cost = (q["ask"] - q["bid"] + 2 * SLIP * q["mark"]) / data["atr"]
                candidates.append((cost, s, f, discipline.GOLD_EMA, cross))
        for name, flags in data["checks"].items():
            b["checks"] += 1
            b["counts"][name] += 1
            if all(flags):
                q = quotes[s]
                relative_cost = (q["ask"] - q["bid"] + 2 * SLIP * q["mark"]) / data["atr"]
                candidates.append((relative_cost, s, f, name, 1))
        for name, flags in data.get("short_checks", {}).items():
            b["checks"] += 1
            b["counts"][name] += 1
            if all(flags):
                q = quotes[s]
                relative_cost = (q["ask"] - q["bid"] + 2 * SLIP * q["mark"]) / data["atr"]
                candidates.append((relative_cost, s, f, name, -1))

    # Prioritize gold, then lower friction. Rotate ties across strategies.
    confirmed = {
        (f, side)
        for _, s, f, name, side in candidates
        if protected and s == "XAUUSD" and name != "Range reversal"
        and discipline.confirmed_gold(valid, f, side, now)
    }

    def priority(item):
        cost, s, f, name, side = item
        rotation = now // (FRAMES[f] * 60)
        preferred = s == "XAUUSD" and name != "Range reversal" and (f, side) in confirmed
        return (
            protected and s != "XAUUSD", name != discipline.GOLD_EMA, not preferred, cost, s, f,
            0 if name == discipline.GOLD_EMA else (list(RULES).index(name) + rotation) % len(RULES),
        )

    for _, s, f, name, side in sorted(candidates, key=priority):
        why = ""
        if protected and s == "XAUUSD" and s not in b["pos"] and s not in exited:
            why = discipline.gold_gate(valid, f, name, side, now)
            if why:
                discipline.blocked(b, why)
        if not why:
            why = try_entry(b, quotes[s], s, f, name, valid[s, f], exited, side)
            if not why and protected and s == "XAUUSD":
                b["pos"][s]["confirmedTrend"] = (f, side) in confirmed and name != "Range reversal"
        if why:
            record(b, s, f, name, "skip", why, side=side, action="skip")
        if gold is not None and name == discipline.GOLD_EMA:
            gold["last"] = {"at": now, "frame": f, "side": side, "outcome": why or "Entered"}
            if why:
                reason = "Costs" if why.startswith("Costs:") else why
                gold["blocks"][reason] = gold["blocks"].get(reason, 0) + 1
    return b["checks"] - before


def is_exit(event):
    if "action" in event:
        return event["action"] == "exit"
    return "pnl" in event or (event["kind"] == "sell" and event.get("side") != -1)


def trace_scan(b, quotes, series, checks):
    """Record actual outcomes at each checkpoint so the dashboard can replay quiet scans too."""
    now = b["at"]
    if b.get("policy") == discipline.VERSION:
        status = sizing.usage(b["pos"], b["nav"], b["peak"], b["base"], ASSETS)
        gold = []
        for agent in [discipline.GOLD_EMA, *RULES]:
            for side in (1, -1):
                proof = sizing.evidence(b["closed"], now, "XAUUSD", agent, side, ASSETS)
                ceiling = max(0, b["nav"]) * sizing.TIERS[proof["tier"]][0] * status["brake"]
                gold.append(dict(agent=agent, side=side, marginCap=ceiling, **proof))
        b["sizing"] = {**status, "gold": gold}
    events = [e for e in b["events"] if e["at"] == now]
    fresh = [s for s, q in quotes.items() if q.get("status") == "Fresh"]
    available = sum(
        s in fresh
        and d["end"] == now // (FRAMES[f] * 60) * (FRAMES[f] * 60)
        and d["end"] <= quotes[s]["ts"]
        for (s, f), d in series.items()
    )
    trace = {
        "at": now,
        "fresh": len(fresh),
        "total": len(ASSETS),
        "available": available,
        "checks": checks,
        "counts": {
            name: sum(e["agent"] == name and not is_exit(e) for e in events) for name in RULES
        },
        "opened": sum(e["kind"] != "skip" and not is_exit(e) for e in events),
        "blocked": sum(e["kind"] == "skip" for e in events),
        "exits": sum(is_exit(e) for e in events),
        "held": len(b["pos"]),
        "exposure": sum(p["size"] for p in b["pos"].values()),
        "exposureCap": b.get("sizing", {}).get("cap", 0.05),
        "nav": b["nav"],
        "gate": "Ended"
        if b["done"]
        else "Halted"
        if b["halt"]
        else "Paused"
        if b["pause"]
        else "Active",
    }
    b["scans"] = (b.get("scans", []) + [trace])[-60:]
