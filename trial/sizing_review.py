"""Read-only sizing replay over main paper fills. Never fetch prices or modify the worker."""

import json
from collections import defaultdict
from pathlib import Path

import sizing
from live import reported_trade
from portfolio import ASSETS, SLIP, START

ROOT = Path(__file__).resolve().parent


def replay(fills, groups=None):
    """Use realized equity and concurrent entry commitments. No tick path is assumed."""
    events = defaultdict(lambda: ([], []))
    for i, p in enumerate(fills):
        if p["exit_time"] <= p["entry_time"]:
            raise ValueError("Expected an exit after entry")
        events[p["entry_time"]][1].append(i)
        events[p["exit_time"]][0].append(i)
    nav = START
    book = {"peak": START, "base": START, "pos": {}}
    day = None
    history, rows = [], []
    for now, (exits, entries) in sorted(events.items()):
        if now // 86400 != day:
            day = now // 86400
            book["base"] = nav
        for i in exits:
            p = fills[i]
            opened = book["pos"].pop(i, None)
            size = opened["size"] if opened else 0
            rate = p["pnl"] / sizing.notional(p)
            reference = p.get("sizing", {}).get("reference", sizing.notional(p))
            nav += size * rate
            rows.append(
                {
                    "symbol": p["symbol"],
                    "at": now,
                    "rate": rate,
                    "size": size,
                    "baseline": reference * rate,
                    "adaptive": size * rate,
                }
            )
            if opened:
                # Evidence is normalized. Retain the original net and matching denominator.
                history.append(p)
        book["peak"] = max(book["peak"], nav)
        # The ledger is in exit order. Never use that as a tie-break for simultaneous entries.
        def priority(i):
            p = fills[i]
            return (p["symbol"] != "XAUUSD", p["symbol"], p.get("frame", ""), p["agent"])

        for i in sorted(entries, key=priority):
            p = fills[i]
            side, entry = p.get("side", 1), p["entry"]
            fraction = p.get("entry_check", {}).get("spread", 0) / 10000
            spread = fraction * entry / (1 + side * SLIP) / (1 + side * fraction / 2)
            proposal, _ = sizing.propose(
                book,
                nav,
                history,
                now,
                p["symbol"],
                p["agent"],
                side,
                entry,
                p["stop"],
                sizing.notional(p),
                groups=groups,
                spread=spread,
                allocation=p.get("allocation", 1),
            )
            if proposal:
                book["pos"][i] = {
                    "symbol": p["symbol"],
                    "size": proposal["size"],
                    "qty": proposal["qty"],
                    "side": side,
                    "entry": entry,
                    "mark": entry,
                    "pnl": 0.0,
                    "plan": {"risk": proposal["stopRisk"]},
                    "sizing": proposal,
                }
    return rows


def summary(rows):
    # An intentionally retrospective control with identical total entry dollars.
    avg = sum(p["size"] for p in rows) / len(rows) if rows else 0
    metrics = {}
    for key in ("baseline", "adaptive", "flat"):
        exits = defaultdict(float)
        for p in rows:
            exits[p["at"]] += p["rate"] * avg if key == "flat" else p[key]
        peak = net = dd = 0.0
        for _, value in sorted(exits.items()):
            net += value
            peak = max(net, peak)
            dd = max(dd, peak - net)
        metrics[key] = (net, dd)
    return metrics


def main():
    def read(name):
        return json.loads((ROOT / name).read_text("utf8"))

    markets = replay(read("markets.json")["closed"], ASSETS)
    accounts = {
        "Markets": markets,
        "Gold subset": [r for r in markets if r["symbol"] == "XAUUSD"],
    }
    crypto = []
    for frame, book in read("state.json")["books"].items():
        rows = replay([reported_trade(p) for p in book["closed"]])
        accounts[frame] = rows
        crypto.extend(rows)
    accounts["Crypto sum"] = crypto
    print(
        "Closed fills only. Each pair is net / realized drawdown in USD. Gold is in Markets."
    )
    print(
        "Account      Fills Skips  Old size            Adaptive            Equal dollars"
    )
    for name, rows in accounts.items():
        cells = [f"{net:+8.2f} / {dd:7.2f}" for net, dd in summary(rows).values()]
        skipped = sum(p["size"] == 0 for p in rows)
        print(f"{name:12} {len(rows):5} {skipped:4}  " + "  ".join(cells))


if __name__ == "__main__":
    main()
