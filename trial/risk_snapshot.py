"""Provide a local replay for older workers without changing any ledger."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent
FIELDS = ("symbol", "frame", "rule", "agent", "side", "opened", "closed", "pnl")


def risk_tape(book):
    return [
        {k: p.get(k) for k in FIELDS}
        | ({"emaAligned": p["emaAligned"]} if "emaAligned" in p else {})
        for p in book["closed"]
    ]


def export(root):
    result = {}
    for source in ("markets", "crypto"):
        try:
            book = json.loads((root / f"forward-{source}.json").read_text("utf8"))
            if book["version"] != 1:
                continue
            meta = {k: book[k] for k in ("trial", "end", "at")}
            result[source] = dict(meta, riskTape=risk_tape(book))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue
    path = root / "risk_snapshot.js"
    tmp = path.with_suffix(".tmp")
    tmp.write_text("window.riskSnapshot=" + json.dumps(result, allow_nan=False), "utf8")
    tmp.replace(path)


if __name__ == "__main__":
    export(ROOT)
