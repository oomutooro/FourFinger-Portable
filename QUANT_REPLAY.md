# Quant risk replay

Open Dashboard.cmd and choose **Strategy experiments → Parallel tests**. Scroll to **Quant risk replay** and select a market, symbol or timeframe. For a console breakdown run `node trial/quant.js` from the project folder. No extra packages are required.

Dashboard.cmd builds a local, ignored risk_snapshot.js from the two forward ledgers. This supports workers already running before the update. Reopen Dashboard.cmd to refresh those readings. After a normal worker restart, new snapshots include the fills directly. Check the displayed timestamp. This experiment has no effect on orders, learning, main account sizing or M1.

## Method

The [probability and statistics material](https://github.com/51bodila/quant-trading-math) and [portfolio risk examples](https://github.com/51bodila/quant-trading-math/blob/main/qtmath/level08_portfolio_risk.py) inspired this independent implementation. The sample threshold and sizing rule are FourFinger research choices.

* Start with the nine independent forward studies on M5 through H1. Keep their actual simulated entries, exits and net P&L including modeled costs. Assume costs scale proportionally. No extra fills, leverage, financing or fixed fees are simulated.
* For each entry, include only baseline exits strictly earlier than the entry. Pool timeframes and symbols in the same asset group, study and direction. The original signals study pools its component strategies. After 20 such closes, halve the $100 entry if the mean net P&L is zero or negative. Never increase exposure. Filtering the display happens after this decision.
* Compare with an equal-sized entry on every displayed trade using the same total dollars as the adaptive replay. This retrospective control uses the final average size. It helps separate timing from simply risking less. It does not match time in market or simultaneous exposure.
* Maximum drawdown measures the largest drop from a prior peak in cumulative realized USD, starting at zero and combining simultaneous exits. Open losses are excluded. The worst 5% column is the average signed net P&L of the lowest 5% of exits rounded up to a whole trade. It is hidden below 20 exits and can still reflect a single loss at 20.

## First review on 29 December 2026 at 15:32 EAT

For a separate follow-up run `node trial/quant.js --new`. The comparison includes only trades entered from 16:00 EAT on 29 December 2026 onward. Earlier exits still inform decisions. This cutoff was chosen before those entries.

Net simulated USD. Rows overlap and must not be added together. Markets includes all non-crypto groups. The CLI recalculates as the worker saves more trades.

| Selection | Exits | Halved | Original | Adaptive | Fixed |
|---|---:|---:|---:|---:|---:|
| Markets EMA 5/8 | 301 | 48 | -1.293 | +0.518 | -1.190 |
| Markets EMA 5/8 with trail | 302 | 53 | -1.977 | -0.012 | -1.804 |
| Markets four EMA trend | 302 | 21 | -0.181 | -2.136 | -0.174 |
| Metals | 358 | 37 | +1.493 | +1.988 | +1.416 |
| Gold | 168 | 16 | -7.089 | -6.846 | -6.752 |
| Forex | 243 | 55 | -15.149 | -13.377 | -13.435 |

The EMA 5/8 result merits another test. Gold failed to beat the fixed control and the four EMA trend lost more. Keep this rule experimental. The studies share quotes and overlapping trades, so these counts overstate the number of independent observations. Future evaluation should keep the rule frozen and examine new entries separately across multiple sessions, including drawdown and tail losses. Avoid selecting a winner from this short sample.
