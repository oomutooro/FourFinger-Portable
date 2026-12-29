"""Entry checks for the multi-asset paper book. Inputs are closed bid/ask-mid candles."""

from datetime import datetime
from math import isfinite
from typing import TypedDict

import pandas as pd

# Displayed verbatim by the dashboard. Each entry needs all three conditions.
RULES = {
    "Pullback": [
        "EMA 20 above EMA 50",
        "Price recrossed EMA 20 upward",
        "EMA 50 rising over 5 bars",
    ],
    "MACD": ["MACD crossed above signal", "MACD above zero", "Close above EMA 50"],
    "Range reversal": [
        "Stochastic recovered above 20",
        "Close below range midpoint",
        "Small EMA gap vs ATR",
    ],
    "Squeeze": [
        "Prior volatility in bottom quartile",
        "Close above prior upper band",
        "Band width expanding",
    ],
}


def epoch(iso):
    value = datetime.fromisoformat(iso)
    if value.tzinfo is None:
        raise ValueError("Missing time zone")
    return int(value.timestamp())


class Analysis(TypedDict):
    end: int
    atr: float
    close: float
    candles: list[list[float]]
    checks: dict[str, list[bool]]
    short_checks: dict[str, list[bool]]
    exits: dict[str, bool]
    short_exits: dict[str, bool]


def closed_bars(payload, symbol, minutes, now, *, limit=120):
    """Validate OHLC values, bar alignment and identity before using a feed."""
    interval = {60: "1h", 240: "4h", 1440: "1d"}.get(minutes, f"{minutes}m")
    if payload["symbol"] != symbol or payload["interval"] != interval:
        raise ValueError("Mismatched series")
    step = minutes * 60
    history = {}
    for raw in payload["bars"]:
        ts = epoch(raw["openTime"])
        if raw.get("isOpen") is not False or ts + step > now:
            continue
        op, hi, lo, close = (float(raw[k]) for k in ("open", "high", "low", "close"))
        if ts % step or not (0 < lo <= min(op, close) <= max(op, close) <= hi < float("inf")):
            raise ValueError("Invalid candle")
        if ts in history:
            raise ValueError("Duplicate candle")
        history[ts] = [ts, op, hi, lo, close]
    rows = sorted(history.values())[-limit:]
    if len(rows) < 65:
        raise ValueError("Short history")
    return rows


def analyze(payload, symbol, minutes, now) -> Analysis:
    """Evaluate once per completed bar. Ignore the forming candle even if it has moved."""
    rows = closed_bars(payload, symbol, minutes, now)
    step = minutes * 60
    end = now // step * step
    return evaluate(rows, step, end)


def evaluate(rows, step, end) -> Analysis:
    """Use the same 120-bar window for the live scanner and historical replay."""
    rows = rows[-120:]
    if len(rows) < 65:
        raise ValueError("Short history")
    # Ignore previous sessions at the point of entry. Do not invent missing bars.
    if rows[-1][0] != end - step or rows[-3][0] != end - 3 * step:
        raise ValueError("Waiting for consecutive closes")
    d = pd.DataFrame(rows, columns=pd.Index(["ts", "open", "high", "low", "close"]))
    c, h, low = d.close, d.high, d.low

    def ema(series, length):
        return series.ewm(span=length, adjust=False).mean()

    fast, slow = ema(c, 20), ema(c, 50)
    macd = ema(c, 12) - ema(c, 26)
    hist = macd - ema(macd, 9)
    top, bottom = h.rolling(14).max(), low.rolling(14).min()
    k = 100 * (c - bottom) / (top - bottom).replace(0, float("nan"))
    mid = c.rolling(20).mean()
    width = 2 * c.rolling(20).std()
    upper = mid + width
    tr = pd.concat([h - low, (h - c.shift()).abs(), (low - c.shift()).abs()], axis=1).max(axis=1)
    atr = float(tr.tail(14).mean())
    if not isfinite(atr) or atr <= 0:
        raise ValueError("No price movement")
    last = c.iloc[-1]
    conditions = {
        "Pullback": (
            fast.iloc[-1] > slow.iloc[-1],
            c.iloc[-2] <= fast.iloc[-2] and last > fast.iloc[-1],
            slow.iloc[-1] > slow.iloc[-6],
        ),
        "MACD": (hist.iloc[-2] <= 0 < hist.iloc[-1], macd.iloc[-1] > 0, last > slow.iloc[-1]),
        "Range reversal": (
            k.iloc[-2] <= 20 < k.iloc[-1],
            last < (top.iloc[-1] + bottom.iloc[-1]) / 2,
            abs(fast.iloc[-1] - slow.iloc[-1]) < atr,
        ),
        "Squeeze": (
            width.iloc[-2] <= width.iloc[-42:-2].quantile(0.25),
            last > upper.iloc[-2],
            width.iloc[-1] > width.iloc[-2],
        ),
    }
    short_conditions = {
        "Pullback": (
            fast.iloc[-1] < slow.iloc[-1],
            c.iloc[-2] >= fast.iloc[-2] and last < fast.iloc[-1],
            slow.iloc[-1] < slow.iloc[-6],
        ),
        "MACD": (hist.iloc[-2] >= 0 > hist.iloc[-1], macd.iloc[-1] < 0, last < slow.iloc[-1]),
        "Range reversal": (
            k.iloc[-2] >= 80 > k.iloc[-1],
            last > (top.iloc[-1] + bottom.iloc[-1]) / 2,
            abs(fast.iloc[-1] - slow.iloc[-1]) < atr,
        ),
        "Squeeze": (
            width.iloc[-2] <= width.iloc[-42:-2].quantile(0.25),
            last < mid.iloc[-2] - width.iloc[-2],
            width.iloc[-1] > width.iloc[-2],
        ),
    }
    exits = {
        "Pullback": last < fast.iloc[-1],
        "MACD": hist.iloc[-1] < 0,
        "Range reversal": k.iloc[-1] >= 80 or last >= mid.iloc[-1],
        "Squeeze": last < mid.iloc[-1],
    }
    short_exits = {
        "Pullback": last > fast.iloc[-1],
        "MACD": hist.iloc[-1] > 0,
        "Range reversal": k.iloc[-1] <= 20 or last <= mid.iloc[-1],
        "Squeeze": last > mid.iloc[-1],
    }
    return Analysis(
        end=end,
        atr=atr,
        close=float(last),
        candles=[r + [float(v)] for r, v in zip(rows, slow)],
        checks={name: list(map(bool, flags)) for name, flags in conditions.items()},
        short_checks={name: list(map(bool, flags)) for name, flags in short_conditions.items()},
        exits={name: bool(value) for name, value in exits.items()},
        short_exits={name: bool(value) for name, value in short_exits.items()},
    )
