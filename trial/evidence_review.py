"""Read published snapshots only. No strategy imports, worker controls or network."""

import json
from collections import Counter
from datetime import datetime, timedelta, timezone
from math import isclose
from pathlib import Path

from entry_costs import CRYPTO_FEE, CRYPTO_SLIP

ROOT = Path(__file__).resolve().parent
EAT = timezone(timedelta(hours=3))
STEPS = {"M1": 60, "M5": 300, "M15": 900, "M30": 1800, "H1": 3600}
METALS = ("XAUUSD", "XAGUSD", "XPTUSD", "XPDUSD")


def stamp(t):
    return datetime.fromtimestamp(t, EAT).strftime("%Y-%m-%d %H:%M:%S")


def decompose(p: dict) -> dict:
    side = p.get("side", 1)
    qty = p["qty"]
    entry = p["entry"] / (1 + side * CRYPTO_SLIP)
    exit_price = p["exit"] / (1 - side * CRYPTO_SLIP)
    gross = qty * side * (exit_price - entry)
    slip = qty * CRYPTO_SLIP * (entry + exit_price)
    fees = qty * CRYPTO_FEE * (p["entry"] + p["exit"])
    if not isclose(gross - fees - slip, p["pnl"], abs_tol=1e-7):
        raise ValueError("Cost model does not reconcile with published P&L")
    return dict(
        p, gross=gross, fees=fees, slip=slip, direction="Short" if side < 0 else "Long"
    )


def ema_gap(rows, step, when):
    target = when // step * step - step
    for bar in rows:
        if bar[0] == target and bar[5]:
            return f"{100 * (bar[4] / bar[5] - 1):+.3f}%"
    return "Unavailable"


def breakdown(label, trades):
    amounts = [sum(t[k] for t in trades) for k in ("gross", "fees", "slip", "pnl")]
    return (
        f"| {label} | {len(trades)} | {sum(t['gross'] > 0 for t in trades)} | "
        f"{sum(t['pnl'] > 0 for t in trades)} | "
        + " | ".join(f"{a:.3f}" for a in amounts)
        + " |"
    )


def report(crypto, markets):
    today = stamp(crypto["at"])[:10]
    trades = [
        decompose(dict(p, frame=f))
        for f, b in crypto["books"].items()
        for p in b["closed"]
        if stamp(p["exit_time"])[:10] == today
    ]
    counts = Counter(t["entry_time"] for t in trades)
    simultaneous = [t for t in trades if counts[t["entry_time"]] > 1]
    lines = [
        f"# Forward evidence · {today}",
        "",
        f"Crypto snapshot {stamp(crypto['at'])} EAT. Markets snapshot {stamp(markets['book']['at'])} EAT.",
        "Each source uses its own checkpoint. Dollar figures are simulated.",
        "",
        "## Main crypto trades closed today",
        "",
        "Published net includes the existing two-sided fee correction. Gross reverses modeled slippage.",
        "Fees and slippage are positive costs. Groups overlap. Totals exclude open positions.",
        "",
        "| Group | Closed | Gross wins | Net wins | Gross | Fees | Slippage | Net |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
        breakdown("All", trades),
    ]
    for key in ("agent", "frame", "direction", "symbol"):
        for label in sorted({t[key] for t in trades}):
            lines.append(breakdown(label, [t for t in trades if t[key] == label]))
    lines.extend(
        [
            breakdown("Shared entry timestamp", simultaneous),
            "",
            f"{len(counts)} distinct entry seconds among today’s exits.",
            "Shared timestamps indicate overlapping exposure. They cannot establish causation.",
            "",
            "## Historical short trend labels to review",
            "",
            "Rows labelled below EMA50 on a short exit.",
            "Each gap compares the last completed close to EMA50. Positive means above.",
            "This checks the 50-period leg only. Missing bars are never interpolated.",
            "",
            "| Symbol | Frame | Entry EAT | Entry gap | Exit EAT | Exit gap |",
            "|---|---|---|---:|---|---:|",
        ]
    )
    for t in trades:
        if (t["direction"], t["agent"], t["exit_reason"]) != (
            "Short",
            "trend",
            "below EMA50",
        ):
            continue
        symbol, f = t["symbol"], t["frame"]
        bars = (
            crypto["monitor"]["markets"].get(f, {}).get(symbol, {}).get("candles", [])
        )
        a, b = t["entry_time"], t["exit_time"]
        lines.append(
            f"| {symbol} | {f} | {stamp(a)} | {ema_gap(bars, STEPS[f], a)} | "
            f"{stamp(b)} | {ema_gap(bars, STEPS[f], b)} |"
        )
    lines.extend(
        [
            "",
            "## Main metals since trial start",
            "",
            "| Symbol | Closed | Wins | Net USD |",
            "|---|---:|---:|---:|",
        ]
    )
    for sym in METALS:
        group = [p for p in markets["book"]["closed"] if p["symbol"] == sym]
        lines.append(
            f"| {sym} | {len(group)} | {sum(p['pnl'] > 0 for p in group)} | "
            f"{sum(p['pnl'] for p in group):+.3f} |"
        )
    lines.extend(
        [
            "",
            "## Separate forward observations",
            "",
            "One-bar vote and twelve-bar comparison have different start times and eligibility.",
            "A dash means no completed calls. No archived replays are included.",
            "Selected net uses the accepted subset. Windows overlap across instruments and time.",
            "Earliest maturity assumes no missing scans. Rejected windows also remain pending.",
            "",
            "| Group | Calls | Vote net | Pending | Earliest EAT | Matched | Selected | Net | Gaps |",
            "|---|---:|---:|---:|---|---:|---:|---:|---:|",
        ]
    )
    for source, snapshot in (("Metals", markets), ("Crypto", crypto)):
        run = snapshot["parallel"]
        primary = snapshot.get("book", snapshot)
        if run["at"] != primary["at"] or run["trial"] != primary["start"]:
            raise ValueError("Mismatched checkpoint")
        for label in METALS if source == "Metals" else ("Crypto",):
            series = [
                s
                for s in run["series"].values()
                if label == "Crypto" or s["symbol"] == label
            ]
            votes = Counter()
            selected = Counter()
            pending = []
            matched = gaps = 0
            for s in series:
                votes.update(s.get("review", {}).get("returns", {}).get("lower", {}))
                lab = s.get("lab", {})
                scores = lab.get("scores", {})
                selected.update(scores.get("accepted", {}))
                matched += scores.get("dynamic", {}).get("n", 0)
                gaps += lab.get("gaps", 0)
                pending.extend(
                    p["end"] + 12 * STEPS[s["frame"]] for p in lab.get("pending", [])
                )
            first = stamp(min(pending)) if pending else "—"
            a_net = f"{votes['net']:+.3f}" if votes["n"] else "—"
            b_net = f"{selected['net']:+.3f}" if selected["n"] else "—"
            lines.append(
                f"| {label} | {votes['n']} | {a_net} | {len(pending)} | {first} | "
                f"{matched} | {selected['n']} | {b_net} | {gaps} |"
            )
    return "\n".join(lines) + "\n"


def main():
    crypto, markets = [
        json.loads((ROOT / name).read_text("utf8").split("=", 1)[1].strip().rstrip(";"))
        for name in ("snapshot.js", "markets.js")
    ]
    result = report(crypto, markets)
    path = (
        ROOT
        / "reports"
        / ("evidence-" + stamp(crypto["at"]).replace(":", "").replace(" ", "-") + ".md")
    )
    path.parent.mkdir(exist_ok=True)
    path.write_text(result, encoding="utf8")
    print(path)


if __name__ == "__main__":
    main()
