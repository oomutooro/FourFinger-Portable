"""Read-only dashboard data built after the paper worker saves its checkpoint."""

from math import isfinite

import trade_plan
from entry_costs import crypto_check
from rules import indicators, names


def number(value):
    return float(value) if isfinite(value) else None


def market(quote, mark, evaluated):
    bars, signal, bullish = quote
    ema, slow, rsi, _, lower, high, volume = indicators(bars)
    # signals() shifts the rules forward one row. The last row is still forming.
    last, previous = -2, -3
    prior_trend = bars.close.iloc[previous] > ema.iloc[previous] > slow.iloc[previous]
    candles = [
        [int(ts), op, hi, lo, close, round(avg, 10), round(medium, 10)]
        for ts, op, hi, lo, close, avg, medium in zip(
            bars.ts.tail(64),
            bars.open.tail(64),
            bars.high.tail(64),
            bars.low.tail(64),
            bars.close.tail(64),
            ema.tail(64),
            bars.close.ewm(span=20, adjust=False).mean().tail(64),
        )
    ]
    def check(side):
        value = crypto_check(float(mark), float(bars.close.iloc[last]), float(signal.atr), short=side < 0)
        value["plan"] = trade_plan.calculate(
            candles[:-1], float(mark), float(mark), float(signal.atr), side, "Crypto"
        )
        return value

    return {
        "candles": candles,
        "mark": float(mark),
        "atr": number(signal.atr),
        "costCheck": check(1),
        "evaluated": evaluated,
        "bullish": bullish,
        "buy": [bool(signal[f"buy{i}"]) for i in range(len(names))],
        "sell": [bool(signal[f"sell{i}"]) for i in range(len(names))],
        "shortBuy": [bool(signal[f"short_buy{i}"]) for i in range(len(names))],
        "shortSell": [bool(signal[f"short_sell{i}"]) for i in range(len(names))],
        "shortCost": check(-1),
        "slow": number(slow.iloc[last]),
        "priorTrend": bool(prior_trend),
        "rising": bool(slow.iloc[last] > slow.iloc[last - 20]),
        "rsi": number(rsi.iloc[last]),
        "priorRsi": number(rsi.iloc[previous]),
        "priorLower": number(lower.iloc[previous]),
        "high": number(high.iloc[last]),
        "volume": number(bars.volume.iloc[last]),
        "average": number(volume.iloc[last]),
    }


def describe(quotes, scans, coins, frames, fee, slip):
    # Use the worker's accepted pairs and M1 marks. No independent data feed.
    markets = {
        frame: {
            symbol: market(quotes[symbol, frame], quotes[symbol, "M1"][0].close.iloc[-1], evaluated)
            for symbol, evaluated in scanned.items()
        }
        for frame, scanned in scans.items()
    }
    return {"markets": markets, "coins": coins, "minutes": frames, "fee": fee, "slip": slip}
