# Net profit after costs

The main paper accounts began using `net-v1` on 31 December 2026 at 10:21 EAT. Only new positions receive the plan. Older positions retain their exits. Independent experiments and frozen backtests keep their existing assumptions. No extra worker or broker connection is required.

## Before entry

The existing volatility, direction, exposure, timing and account checks still apply. A signal reaching the new check must meet **both** conditions.

1. The gross move must cover at least **2.5 times** projected round-trip costs for metals and forex, or **3 times** for crypto, stock CFDs and the other regional instruments.
2. Potential net profit must cover at least the estimated loss at the existing stop, including costs. The 1:1 minimum is a screening assumption. A winning trade or a particular win rate is never guaranteed.

The scenario uses completed candles. It caps the favorable move at three average true ranges minus any favorable drift since the signal close. For a buy, nearer resistance limits the estimate. For a sell, nearer support does. The worker considers confirmed five-bar pivots and the prior 20-bar channel. This is a potential move, not a probability-weighted forecast or a new take-profit order.

The estimate deducts the spread, entry and exit slippage, and commissions on both fills. A constant absolute spread is assumed. USD-base forex gains convert at the projected ask and losses at the bid. Markets uses the quoted spread and 0.01% slippage per side with no separate commission. Crypto uses 0.10% fees and 0.05% slippage per side plus a 0.02% estimated round-trip spread reserve. The reserve is used for qualification and protection only. It is not deducted again from the crypto ledger. Actual broker fees, financing, borrowing and changes in liquidity are outside this simulation.

## During a trade

The worker tracks peak net profit at sampled prices. When that peak after any spread reserve reaches 1.5 times estimated costs, the protective exit threshold rises to the larger of half the peak or the reserve plus 1.1 times costs. The previous one-risk-unit rule also remains active. Protection never moves down. An observed retreat to or below the threshold triggers a paper exit at the sampled price.

This does not hold a losing trade open to wait for fees. Stops, risk exits, reversals, time limits and trial expiry can close a position earlier. Gaps and sampling delays can produce smaller wins or losses. A positive net result can still be smaller than the costs paid.

## Reading the dashboard

* **Markets** and **Crypto bots** show both direction scenarios at $100, independent of whether a signal is present. The first room check uses basis points. The profit estimate and stop risk use USD.
* **Scorecard → Net profit after costs** shows plans at the proposed size, including all new fills and up to 20 recent net-check rejections per account. Earlier checks have their own block counts. A missing estimate means that data was unavailable.
* Realized profit already includes modeled costs. The count of wins exceeding costs compares realized net less the crypto reserve against the projected cost budget. It does not subtract charges from the account again. The floor is an exit trigger, not a guaranteed fill.
