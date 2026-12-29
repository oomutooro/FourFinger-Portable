"""Read-only closed-trade review for a local-time interval. Excludes open positions."""

import argparse
import csv
import json
from collections import defaultdict
from datetime import datetime
from pathlib import Path
from statistics import fmean

from live import fee, reported_trade, slip
from portfolio import ASSETS

ROOT = Path(__file__).resolve().parent
RULES = {
    "momentum": "EMA momentum",
    "guarded": "Guarded breakout",
    "confirmed": "Confirmed trend",
    "current": "Original long signals",
    "trail": "Original longs + trail",
    "cross": "EMA 5/8",
    "crossTrail": "EMA 5/8 + trail",
    "slow": "EMA 20/50",
    "stack": "Four EMA trend",
}


def local(t):
    return datetime.fromtimestamp(t).isoformat(sep=" ", timespec="seconds")


def read(name):
    return json.loads((ROOT / (name + ".json")).read_text("utf8"))


def collect(start, end):
    rows = []

    def add(p, book, frame, parallel):
        entered, exited = (
            (p["opened"], p["closed"]) if parallel else (p["entry_time"], p["exit_time"])
        )
        if not start <= exited < end:
            return
        crypto = book == "Crypto"
        t = reported_trade(p) if crypto and not parallel else p
        side = p.get("side", 1)
        fill = p["fill"] if parallel else p["exit"]
        qty = p["qty"]
        pre_cost = (
            side * qty * (fill / (1 - side * slip) - p["entry"] / (1 + side * slip))
            if crypto
            else None
        )
        rows.append(
            {
                "account": "Parallel" if parallel else "Main",
                "source": book,
                "market": "Crypto" if crypto else ASSETS[p["symbol"]],
                "symbol": p["symbol"],
                "frame": frame,
                "direction": "Short" if side < 0 else "Long",
                "strategy": RULES[p["rule"]] if parallel else p["agent"],
                "agent": p["agent"],
                "opened": local(entered),
                "closed": local(exited),
                "carry_in": entered < start,
                "entry": p["entry"],
                "exit": fill,
                "exit_reason": p["reason"] if parallel else p["exit_reason"],
                "original_pnl": t.get("recorded_pnl", t["pnl"]),
                "net_usd": t["pnl"],
                "crypto_before_costs": pre_cost,
                "crypto_fees": qty * fee * (p["entry"] + fill) if crypto else None,
                "capital": 100 if parallel else p["cost"] if crypto else p["size"],
            }
        )

    for name, source in [("markets", "Markets"), ("state", "Crypto")]:
        account = read(name)
        run = read("forward-" + source.lower())
        if run["trial"] != account["start"] or run["end"] != account["end"]:
            raise ValueError("The study belongs to another trial")
        if min(account["at"], run["at"]) < end:
            raise ValueError("Choose a cutoff reached by both workers")
        for f, b in account.get("books", {"markets": account}).items():
            for p in b["closed"]:
                add(p, source, p.get("frame", f), False)
        for p in run["closed"]:
            add(p, source, p["frame"], True)
    return sorted(rows, key=lambda r: r["closed"])


def summary(rows):
    groups = defaultdict(list)
    for t in rows:
        scopes = ["All", t["source"]]
        if t["market"] != t["source"]:
            scopes.append(t["market"])
        if t["symbol"] == "XAUUSD":
            scopes.append("Gold")
        for name in scopes:
            for dimension in ["Total", "strategy", "direction", "frame", "exit_reason"]:
                label = t.get(dimension, "All")
                groups[t["account"], name, dimension, label].append(t)
    result = []
    for (book, scope, dimension, label), trades in sorted(groups.items()):
        net = sum(t["net_usd"] for t in trades)
        wins = sum(t["net_usd"] > 0 for t in trades)
        result.append(
            {
                "account": book,
                "scope": scope,
                "split": dimension,
                "label": label,
                "closed": len(trades),
                "wins": wins,
                "recorded_usd": round(sum(t["original_pnl"] for t in trades), 6),
                "net_usd": round(net, 6),
                "mean_trade_pct": round(
                    fmean(t["net_usd"] / t["capital"] for t in trades) * 100, 6
                ),
            }
        )
    return result


def write_csv(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("start", type=datetime.fromisoformat)
    parser.add_argument("end", type=datetime.fromisoformat)
    args = parser.parse_args()
    rows = collect(args.start.timestamp(), args.end.timestamp())
    if not rows:
        parser.error("No exits in this interval")
    output = ROOT / "reports" / f"{args.start:%Y%m%d-%H%M}_{args.end:%Y%m%d-%H%M}"
    output.mkdir(exist_ok=True, parents=True)
    report = summary(rows)
    write_csv(output / "trades.csv", rows)
    write_csv(output / "results.csv", report)
    print(output)
    for item in report:
        if item["split"] == "Total":
            print(
                item["account"],
                item["scope"],
                item["closed"],
                item["wins"],
                item["net_usd"],
                item["mean_trade_pct"],
            )
    crypto = [t for t in rows if t["account"] == "Main" and t["source"] == "Crypto"]
    print(
        "Main crypto before costs, fees, net",
        *(sum(t[k] for t in crypto) for k in ("crypto_before_costs", "crypto_fees", "net_usd")),
    )


if __name__ == "__main__":
    main()
