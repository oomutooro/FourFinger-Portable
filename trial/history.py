"""One-time capture for strategy research. Only public price data is requested."""

import gzip
import json
import time
from concurrent.futures import ThreadPoolExecutor
from math import isfinite
from pathlib import Path

import requests
from conditions import condition
from live import T, coins, get
from market_rules import closed_bars
from portfolio import ASSETS, FRAMES
from world import get as market_get

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / "history"


def interval(frame):
    return "1h" if frame == "H1" else frame[1:] + "m"


def crypto_rows(symbol, frame, until, count=1000):
    """Request bars strictly before the (exclusive) end boundary."""
    data = get(
        "https://api.binance.com/api/v3/klines",
        symbol=symbol + "USDT",
        interval=interval(frame),
        limit=count,
        endTime=until * 1000 - 1,
    ).json()
    step = T[frame] * 60
    result = []
    for bar in data:
        ts = int(bar[0]) // 1000
        o, h, low, c, v = map(float, bar[1:6])
        if not (
            ts % step == 0
            and ts + step <= until
            and 0 < low <= min(o, c) <= max(o, c) <= h < float("inf")
            and isfinite(v)
            and v >= 0
        ):
            raise ValueError("Invalid crypto candle")
        if result and ts != result[-1][0] + step:
            raise ValueError("Missing or repeated crypto bar")
        result.append([ts, o, h, low, c, v])
    if not result or result[-1][0] + step != until:
        raise ValueError("Unexpected history boundary")
    return result


def prior_label(rows, boundary, step):
    recent = [r for r in rows if r[0] + step <= boundary][-21:]
    if not recent or recent[-1][0] + step != boundary:
        return "Unknown"
    return condition([r[4] for r in recent])


def capture(job):
    symbol, frame, start, entries = job
    step = T[frame] * 60
    cutoff = start // step * step
    path = CACHE / f"{start}-{symbol}-{frame}.json.gz"
    if path.is_file():
        return "cached"
    try:
        labels = {}
        if symbol in ASSETS:
            payload = market_get(symbol + "/ohlc", interval=interval(frame), limit=500)
            all_bars = closed_bars(payload, symbol, T[frame], int(time.time()), limit=500)
            rows = [r for r in all_bars if r[0] + step <= cutoff]
            for t in entries:
                labels[t] = prior_label(all_bars, t // step * step, step)
        else:
            recent = crypto_rows(symbol, frame, cutoff)
            rows = crypto_rows(symbol, frame, recent[0][0]) + recent
            for boundary in sorted({t // step * step for t in entries}):
                try:
                    prior = crypto_rows(symbol, frame, boundary, 21)
                    labels.update(
                        {
                            t: prior_label(prior, boundary, step)
                            for t in entries
                            if t // step * step == boundary
                        }
                    )
                except (requests.RequestException, ValueError, KeyError, IndexError, TypeError):
                    continue
        if len(rows) < (66 if symbol in ASSETS else 201):
            raise ValueError("Not enough pre-trial candles")
        tmp = path.with_suffix(".tmp")
        with gzip.open(tmp, "wt", encoding="utf8") as dest:
            json.dump(
                {"symbol": symbol, "frame": frame, "start": start, "rows": rows, "labels": labels},
                dest,
                allow_nan=False,
            )
        tmp.replace(path)
        return "saved"
    except (
        requests.RequestException,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        OverflowError,
    ) as exc:
        print(symbol, frame, type(exc).__name__, str(exc)[:90], flush=True)
        return "missing"


def jobs():
    markets = json.loads((ROOT / "markets.json").read_text("utf8"))
    crypto = json.loads((ROOT / "state.json").read_text("utf8"))
    for symbols, frames, data in [(ASSETS, FRAMES, markets), (coins, T, crypto)]:
        for symbol in symbols:
            for frame in frames:
                book = data if symbol in ASSETS else crypto["books"][frame]
                entries = [
                    p["entry_time"]
                    for p in [*book["closed"], *book["pos"].values()]
                    if p["symbol"] == symbol
                    and p.get("frame", frame) == frame
                    and "condition" not in p
                ]
                yield symbol, frame, data["start"], entries


def main():
    CACHE.mkdir(exist_ok=True)
    with ThreadPoolExecutor(3) as pool:
        stats = list(pool.map(capture, jobs()))
    print({key: stats.count(key) for key in set(stats)})


if __name__ == "__main__":
    main()
