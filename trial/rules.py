"""Closed-candle indicators and signals for the crypto paper trial."""

import pandas as pd

names = ["trend", "bounce", "breakout"]
reasons = [
    "close > EMA50 > EMA200",
    "RSI crosses above 30 after lower band breach",
    "20 bar high and 1.5x volume",
]
exits = ["below EMA50", "mid-band or RSI 70", "10 bar low"]


def indicators(d):
    c = d.close
    e = c.ewm(span=50, adjust=False).mean()
    slow = c.ewm(span=200, adjust=False).mean()
    gain = c.diff().clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    loss = (-c.diff()).clip(lower=0).ewm(alpha=1 / 14, adjust=False).mean()
    r = 100 * gain / (gain + loss)
    m = c.rolling(20).mean()
    lower = m - 2 * c.rolling(20).std()
    return (
        e,
        slow,
        r,
        m,
        lower,
        d.high.shift().rolling(20).max(),
        d.volume.shift().rolling(20).mean(),
    )


def signals(d, filtered=False):
    c, h, low, v = d.close, d.high, d.low, d.volume
    e, slow, r, m, lower, prior_high, avg_volume = indicators(d)
    tr = pd.concat([h - low, (h - c.shift()).abs(), (low - c.shift()).abs()], axis=1).max(axis=1)
    z = d[["open", "low", "close"]].copy()
    z["atr"] = pd.Series(tr.rolling(14).mean(), index=c.index).shift()
    for i, (buy, sell) in enumerate(
        [
            ((c > e) & (e > slow), c < e),
            ((r.shift() < 30) & (r >= 30) & (c.shift() < lower.shift()), (c >= m) | (r >= 70)),
            (
                (c > prior_high) & (v > 1.5 * avg_volume) & (v > 0),
                c < low.shift().rolling(10).min(),
            ),
        ]
    ):
        if filtered:
            # Trend only on fresh entry; avoid buying into prolonged declines.
            if i == 0:
                buy = buy & ~buy.shift(fill_value=False)
            if i == 1:
                buy = buy & (slow > slow.shift(20))
            if i == 2:
                buy = buy & (c > slow)
        z["buy" + str(i)] = buy.shift(fill_value=False)
        z["sell" + str(i)] = sell.shift(fill_value=False)
    # Inverse closed-candle setups for the restricted paper short book.
    prior_low = d.low.shift().rolling(20).min()
    upper = m + 2 * c.rolling(20).std()
    short_rules = [
        ((c < e) & (e < slow), c > e),
        ((r.shift() > 70) & (r <= 70) & (c.shift() > upper.shift()), (c <= m) | (r <= 30)),
        ((c < prior_low) & (v > 1.5 * avg_volume) & (v > 0), c > d.high.shift().rolling(10).max()),
    ]
    for i, (short_buy, short_sell) in enumerate(short_rules):
        if filtered:
            if i == 0:
                short_buy = short_buy & ~short_buy.shift(fill_value=False)
            if i == 1:
                short_buy = short_buy & (slow < slow.shift(20))
            if i == 2:
                short_buy = short_buy & (c < slow)
        z["short_buy" + str(i)] = short_buy.shift(fill_value=False)
        z["short_sell" + str(i)] = short_sell.shift(fill_value=False)
    return z.iloc[200:]
