# Gold priority and capital protection

## 31 December update · Gold EMA 5/8

The Markets paper account began evaluating a dedicated gold crossover at 09:42:44 EAT on 31 December 2026. The earlier four strategies remain available except for new M5 gold range reversals. Ten historical M5 gold range reversals earned −$0.11 in total, including two losses under the 30 December policy. Pausing them is a provisional decision. Existing positions keep their exits.

* On M5, M15, M30 and H1, EMA 5 crossing above EMA 8 triggers a buy candidate. Crossing below triggers a sell candidate. A new cross is required. A persistent trend cannot trigger repeated entries. Both sides use completed candles.
* The dedicated entry requires matching EMA 20/50 direction **on the signal frame** and a close within 1.5 ATR of EMA 20. It runs independently of the companion-frame and efficiency checks for the older gold setups. This is a separate signal path in the same account. Qualifying crosses take priority in the same scan. A blocked candidate does not override another eligible setup.
* Existing main limits apply, including quote freshness, trading costs, a single position per instrument, up to 1% of equity in one position, 2% per asset class, 5% overall, and the modeled stop-risk ceiling of 0.1%. A gold position in another timeframe can block the crossover. No additional balance or real order connection is used.
* The main exit can occur on an opposing EMA 5/8 ordering after entry, the two-ATR stop, three-ATR target, twelve-bar time limit, profit retracement or account protection. A position cannot reverse on the scan that closed it.
* **Markets → XAUUSD** shows the last cross and its outcome. **Scorecard → Gold EMA 5/8** separates actual paper fills from the independent crossover study. Check the blocked counts if signals do not turn into trades. The original four-strategy counters remain separate from the dedicated gold bar count.
* The existing study records EMA 20/50 alignment at entry. Older entries without that label are excluded from this comparison. Study rows compare aligned and opposed/flat trades within the same signal stream. A skipped entry could have changed future availability, so this split cannot reconstruct a separate portfolio. Study sell outcomes use Kampala entry dates and the 08:00–17:00 local London and New York windows, with overlap reported separately.
* **Scorecard → Crypto · Does trailing help?** compares the original and trailing studies at identical entry seconds for the same strategy, symbol, interval and direction. The final row includes open marks when snapshots match. It can move as prices change. Crypto entry, exposure and exit protections remain unchanged.

### Evidence at rollout

At 09:41 EAT, the 40 closed gold crossover sells across the trial earned $1.34. London alone contributed +$2.42 over five trades, overlap +$0.72 over seven, New York alone −$0.59 over ten and other hours −$1.21 over 18. Sells were profitable on two of four entry dates. No session restriction was introduced.

For crypto since 30 December's activation, 41 shared closed entries earned −$5.28 with trailing versus −$12.71 with the original exit. Including open marks on 92 common entries changed the comparison to +$50.90 versus +$68.00. The larger reported gain on all closed trailing entries was influenced by which trades had already exited. The primary crypto account retains its existing rules.

An offline check on the frozen pre-trial XAUUSD candles compared the crossover with and without the EMA 20/50 requirement. Each interval used its own empty paper book, no other signals, a one-basis-point half-spread, normal execution costs and the next bar's opening quote. Only eligible consecutive closes were used. Values include the final sampled open marks. The short history and lack of intrabar observations limit this comparison.

| Interval | Without alignment | With alignment | Closed trades without / with |
|---|---:|---:|---:|
| M5 | +$1.09 | +$0.38 | 9 / 6 |
| M15 | −$1.90 | +$0.66 | 7 / 4 |
| M30 | −$0.18 | +$0.33 | 7 / 4 |
| H1 | +$0.40 | −$0.92 | 7 / 4 |

## Original 30 December controls

The 30 December paper policy is called `direction-v1`. It gives XAUUSD first consideration when several symbols qualify in the same Markets scan. It keeps the other markets available and does not reserve capital, force trades, add leverage or place broker orders. See the [morning audit](trial/reports/2026-12-30-morning.md) for the starting evidence. In the first 21 closed gold trades, two H1 shorts made more than the total net gain. Concentrating the account on that sample would be premature.

## Seven changes

1. **Market conditions.** Crypto trend and breakout entries require a signed 20-bar efficiency ratio of at least 0.30 in the proposed direction. Bounce requires a range, a price turn and no opposing companion regime. This uses the existing condition classifier.
2. **Direction.** Crypto directional entries require EMA 5 and 8 in order, EMA 20 and 50 in order on a companion interval, a matching five-bar EMA 50 slope there and a close within 1.5 ATR of the signal EMA 20. Existing BTC, cost and risk checks remain. Only completed bars count. M1 uses M5, M5 uses M15, M15 uses M30, M30 uses H1 and H1 uses M30. Missing or stale confirmation blocks the entry.
3. **Exposure.** One open position per crypto symbol across all frames. With two or more positions already held, reject a candidate correlated at 0.70 or more with at least two existing exposures after accounting for side. Use the last 30 aligned M5 returns. Missing correlation data at that point blocks entry. Existing positions are never forcibly consolidated.
4. **Gold.** Both buys and sells remain possible. Gold MACD, Pullback and Squeeze signals must meet the directional tests and local EMA 20/50 alignment. Gold range reversals require the reversal checks. Existing main signals remain mandatory. Original notional, portfolio, asset class and stop risk caps apply. Other Markets instruments retain their signal rules.
5. **Confirmed trend.** When multiple gold setups compete, favor an existing directional setup that also passes the four-EMA breakout and companion confirmation. The independent confirmed study remains first on Scorecard for comparison. Its own simulated trades never submit main orders.
6. **Exits.** For new main positions, track net profit at fresh sampled quotes after estimated exit costs. Once profit reaches the estimated loss at the original stop, exit on a retreat to half the highest observed net profit or below. Hard stops and risk limits retain priority. The retracement is a sampled exit, not a guaranteed price. Gaps can still produce a loss. Existing positions retain their old exits.
7. **Consolidation.** Pause new EMA 5/8 plus trailing study entries in both books. At review, 626 of 630 closed Markets entries and all 99 crypto entries matched the plain crossover by symbol, frame, direction and second. Preserve history and manage existing positions to completion. This is a duplication decision. The remaining studies still need independent results.

## Review

Open **Dashboard.cmd → Scorecard → Entry and capital protection**. Read each worker's activation timestamp, additional rejection counts, new realized results and gold buy/sell breakdown. Rejections count signals, not unique opportunities. The tally starts when that worker first saves this policy. Before comparing results, account for open positions, costs and different time spent in trades. Main account lifetime totals include earlier rules. Scorecard's independent study review still begins 29 December at 16:00 EAT and uses the prior three-date minimum. That earlier comparison cannot establish the performance of these new main-account checks.

There are no added background jobs. The existing worker sets `policy` and `policyStart` on each main book and tags new fills. The ledgers retain their original start and end times. Reproduce the offline checks with the commands in README.md.
