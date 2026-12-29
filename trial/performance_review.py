"""Descriptive analysis of published paper snapshots. No account writes."""

import json
from collections import Counter
from pathlib import Path
from statistics import median

from evidence_review import METALS, decompose, stamp

ROOT = Path(__file__).resolve().parent
RESTART = "2026-12-29 14:42"


def resumed(p):
    return (
        stamp(p["exit_time"]).startswith(RESTART) and stamp(p["entry_time"]) < RESTART
    )


def row(name, trades):
    if not trades:
        return f"| {name} | 0 | — | — | — | — | — | — |"
    values = [p["pnl"] for p in trades]
    total = sum(values)
    return (
        f"| {name} | {len(values)} | {sum(v > 0 for v in values)} | "
        f"{len({p['entry_time'] for p in trades})} | {total:+.3f} | "
        f"{total / len(values):+.3f} | {median(values):+.3f} | {total - max(values):+.3f} |"
    )


def account(lines, label, trades):
    lines.extend(
        [
            f"## {label} · closed paper trades",
            "",
            "| Group | Exits | Wins | Entry times | Net USD | Mean | Median | Without best |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
            row("All", trades),
            row("Excluding restart exits", [p for p in trades if not resumed(p)]),
            row("Restart exits", [p for p in trades if resumed(p)]),
            row("Cost-screened entries", [p for p in trades if p.get("cost_screen")]),
        ]
    )
    for field in ("agent", "frame", "direction", "date"):
        for name in sorted({p[field] for p in trades}):
            lines.append(row(name, [p for p in trades if p[field] == name]))
    if label == "Markets":
        for sym in METALS:
            group = [p for p in trades if p["symbol"] == sym]
            lines.append(row(sym, group))
            if sym == "XAUUSD":
                lines.append(
                    row("Gold excluding restart", [p for p in group if not resumed(p)])
                )
    else:
        lines.append("")
        for name in ("gross", "fees", "slip", "pnl"):
            lines.append(f"- {name.title()} USD {sum(p[name] for p in trades):+.3f}")
        lines.append(f"- Profitable before costs {sum(p['gross'] > 0 for p in trades)}")
    lines.extend(
        [
            "",
            "### Market condition at entry",
            "",
            "Screened subset requires a recorded cost filter and excludes restart exits.",
            "",
            "| Strategy and condition | Exits | Wins | Entry times | Net USD | Mean | Median | Without best |",
            "|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for name in sorted({p["agent"] for p in trades}):
        group = [p for p in trades if p["agent"] == name]
        for condition in sorted({p.get("condition") or "Unknown" for p in group}):
            part = [p for p in group if (p.get("condition") or "Unknown") == condition]
            lines.append(row(f"{name} / {condition}", part))
            lines.append(
                row(
                    "↳ Screened subset",
                    [p for p in part if p.get("cost_screen") and not resumed(p)],
                )
            )
    lines.append("")


def forecasts(lines, run, label):
    groups = {label: list(run["series"].values())}
    if label == "Markets":
        for sym in METALS:
            groups[sym] = [s for s in groups[label] if s["symbol"] == sym]
    for name, series in groups.items():
        totals = {}
        gaps = pending = 0
        for s in series:
            lab = s.get("lab", {})
            gaps += lab.get("gaps", 0)
            pending += len(lab.get("pending", []))
            for key, value in lab.get("scores", {}).items():
                totals.setdefault(key, Counter()).update(value)
        fixed = [totals.get(str(h), Counter()) for h in (1, 3, 6, 12)]
        accepted = totals.get("accepted", Counter())
        if len({x["n"] for x in fixed}) > 1:
            raise ValueError("Unmatched horizons")
        cells = " | ".join(
            f"{x['net']:+.3f}" if x["n"] else "—" for x in [*fixed, accepted]
        )
        lines.append(
            f"| {name} | {fixed[0]['n']} | {accepted['n']} | {accepted['wins']} | "
            f"{cells} | {pending} | {gaps} |"
        )


def build(crypto, markets):
    lines = [
        "# Paper performance review",
        "",
        "Since trial start. Net results are simulated USD after costs. Closed positions only.",
        "Rows overlap. Entry times count distinct seconds, not independent market events.",
        "Without best removes the largest P&L to show sensitivity to one observation.",
        "Restart exits were held into the first recovery scan at 14:42 EAT on 29 December.",
        "Condition comparisons were chosen after seeing results. Treat them as hypotheses.",
        "",
    ]
    for label, view in (("Crypto", crypto), ("Markets", markets)):
        primary = view.get("book", view)
        run = view["parallel"]
        if (primary["start"], primary["at"]) != (run["trial"], run["at"]):
            raise ValueError("Unmatched account checkpoint")
        trades = []
        books = primary.get("books", {"": primary})
        for frame, book in books.items():
            for p in book["closed"]:
                item = decompose(p) if frame else p
                trades.append(
                    dict(
                        item,
                        frame=frame or p["frame"],
                        date=stamp(p["exit_time"])[:10],
                        direction="Long" if p.get("side", 1) == 1 else "Short",
                    )
                )
        lines.append(
            f"{label} through {stamp(primary['at'])} EAT · {sum(len(b['pos']) for b in books.values())} open"
        )
        lines.append("")
        account(lines, label, trades)
    lines.extend(
        [
            "## Forward exit experiment",
            "",
            "Each fixed exit takes every matched vote at $100. Selected exits skip some votes.",
            "Selected net includes filtering and timing. The saved totals cannot isolate timing",
            "on identical selected entries. Missing or late observations discard incomplete windows.",
            "Windows overlap. These results are separate from account returns. Gold is included in Markets.",
            "",
            "| Group | Matched | Selected | Wins | 1 bar | 3 bars | 6 bars | 12 bars | Selected net | Pending | Discarded |",
            "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    forecasts(lines, markets["parallel"], "Markets")
    forecasts(lines, crypto["parallel"], "Crypto")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    snapshots = [
        json.loads((ROOT / name).read_text("utf8").split("=", 1)[1].strip().rstrip(";"))
        for name in ("snapshot.js", "markets.js")
    ]
    result = build(*snapshots)
    cutoff = stamp(snapshots[0]["at"]).replace(":", "").replace(" ", "-")
    path = ROOT / "reports" / f"performance-{cutoff}.md"
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(result, encoding="utf8")
    print(path.name)
