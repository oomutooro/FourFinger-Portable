# Position sizing for the main paper accounts

Open **Dashboard.cmd → Scorecard → Position sizing**. Markets shares one USD balance. Each crypto timeframe has its own balance. All six started with $10,000. Their buying power stays separate. Chart examples and the $100 research studies have no spending authority. Only new main entries use `stake-v1`. The worker records `sizingStart` separately for Markets and Crypto.

## How much can a trade use?

The engine uses the current equity in the relevant account. These are ceilings, with examples at $10,000. Actual amounts can be smaller.

| Tier | Margin ceiling | At $10,000 | Stop budget | At $10,000 |
|---|---:|---:|---:|---:|
| Reduced | 0.25% | $25 | 0.00625% | $0.625 |
| Starter | 1% | $100 | 0.025% | $2.50 |
| Established | 5% | $500 | 0.05% | $5 |
| Expanded | 10% | $1,000 | 0.1% | $10 |

1. Establish the original two-ATR stop. The estimate of loss per unit uses the same [execution costs](NET_PROFIT.md) as the entry plan, including the crypto spread reserve and the executable stop bid for USD-base conversions. Divide the allowed dollar loss by this estimate to get the largest quantity permitted by the stop.
2. Limit the quantity again by the margin ceiling, uncommitted margin, exposure caps and remaining account and asset class risk. Never round up. Reject proposals below $1 exposure. The net profit test runs at the resulting quantity. All existing signal, timing, duplication, account and correlation checks still apply.
3. At **1×**, a $500 position reserves $500. A favorable move of 0.13% earns $0.65 before costs. The same move against the trade loses $0.65 before costs. This arithmetic explains why even a larger stake can produce small gains. There is no minimum-profit promise.
4. Gold uses fractional ounces. The displayed lot equivalent assumes 100 ounces per paper lot. No broker minimum, step or actual contract specification is implied. USD-base pairs use USD quantity directly. Other symbols retain the existing paper model of exposure divided by entry price.

Used margin is reserved at entry. Free margin equals equity minus used margin. Margin level is equity divided by used margin as a percentage, blank if nothing is reserved. Crypto exposure uses the higher of current marked and entry value for its cap. Markets uses entry value. The default `PAPER_LEVERAGE` in `trial/sizing.py` is 1. A value of 2 is supported for paper sensitivity tests only on Established and Expanded entries. It cannot increase the stop budget. The model omits financing, margin calls, liquidity constraints and broker liquidation rules.

## When the size changes

* Evaluate only exits strictly before the proposed entry. Group by strategy and buy/sell direction within each crypto account, or within each Markets asset class across frames. Gold has its own evidence group and still shares the Metals exposure limit.
* Normalize each trade by its entry exposure so larger stakes do not get extra votes. Use after-cost P&L less any crypto spread reserve. A nonpositive total over the latest six matching exits selects Reduced. With fewer than six, a nonpositive total over the latest twelve in the broader group also selects Reduced. Earlier trades can reduce size.
* Only passed `net-v1` trades count toward increases. Use the latest 30 matching exits. Established requires 12 exits over at least three UTC entry dates. Expanded requires 30 over five dates. The latest six screened returns must sum to a positive value and the full sample must still be positive after removing the best return. A qualifying sample that fails these checks drops to Reduced. Otherwise the default is Starter. Tier changes are reevaluated before every new position.
* A 0.5% drawdown from peak halves both limits. A 1% drawdown quarters them. Total reserved stop risk is capped at 0.5% of account equity and 0.25% per Markets class. The remaining distance to the 3% daily and 10% peak loss limits can reduce the account allowance further. Existing trades count, including their open gains that could be surrendered. A gap or delayed quote can exceed any modeled stop loss.
* Ordinary entries use the original 5% account and 2% Markets class exposure limits. Established or Expanded entries can use up to 25% total and 12% in a Markets class across all holdings. Gold may use this larger pool while an earned position occupies it, subject to gold's own tier. Other Markets entries leave space for up to 1% of equity in gold inside the applicable account and metals caps, crediting any gold already held. If that reservation would leave less than half the requested amount, skip the competing trade. This is space for a future signal. Existing positions, exposure drift or risk limits can still prevent entry.

## Replay on 31 December 2026 before activation

Run `.\runtime\python.exe -B trial\sizing_review.py` from the project folder. This is a read-only replay over recorded closed entries and exits. It uses corrected crypto fees, realized equity and concurrent commitments. It processes simultaneous entries in a fixed order, giving gold priority. The evidence test excludes same-second exits. Unrealized price paths, positions still open at the snapshot, missing signals and changes to exit timing are unavailable. A missing historical spread is treated as zero for stop conversion. The sizing decision uses only information available at entry. The equal-dollar comparison uses the final mean exposure retrospectively.

| Scope | Exits | Skipped in replay | Original net | Adaptive net | Equal-dollar net | Original → adaptive realized drawdown |
|---|---:|---:|---:|---:|---:|---:|
| Markets | 117 | 7 | −$9.25 | −$7.27 | −$7.27 | $11.22 → $8.28 |
| Gold within Markets | 24 | 0 | +$0.52 | +$0.52 | +$0.52 | $1.32 → $1.32 |
| Five crypto accounts combined | 179 | 0 | −$101.75 | −$51.11 | −$47.21 | $104.89 → $51.89 |

The equal-dollar control spreads the same total entry dollars evenly across all original fills in the row, including replay skips. It does not match concurrent exposure or holding time. Drawdown uses cumulative realized dollars with same-time exits combined. The combined crypto row sums dollar outcomes from five separate accounts. Gold overlaps Markets.

**The replay supports reducing loss exposure. It does not establish a profitable edge.** The flat control did better on crypto and tied Markets to the cent. None of these historical exits had the new net screen, so they cannot validate the larger tiers. The original trial expires on 3 January 2027. Five eligible UTC dates are unavailable in this run. Do not shorten the evidence window to force a larger trade.

For new entries, **Did changing size help?** compares actual net with the old size and equal dollars using the same realized fills per account. This panel excludes skipped signals and open positions. Wait for at least 30 new exits over multiple dates before reviewing the difference. Report losing comparisons as well as winners.

## Design references

[CME position sizing](https://www.cmegroup.com/education/courses/trade-and-risk-management/proper-position-size) connects stop distance to allowed loss. [Freqtrade's stake callback](https://github.com/freqtrade/freqtrade/blob/develop/freqtrade/strategy/interface.py) separates the proposed stake, available capital and leverage. [ApexAlgo](https://github.com/Stenvro/ApexAlgo/blob/master/backend/engine/capital.py) separates capital pools and committed funds. The [MT5 settings](https://github.com/soladdev/mt5-trading-bot/blob/main/src/mt5_bot/settings.py) distinguish allocated capital from loss risk. [QuantConnect's risk models](https://www.quantconnect.com/docs/v2/writing-algorithms/algorithm-framework/risk-management/supported-models) cover drawdown and sector exposure. [Quant trading math](https://github.com/51bodila/quant-trading-math) discusses evidence and risk. The thresholds above are local paper assumptions. No upstream trading code, installer, live orders or new background service was added.
