# Strategy performance audit

Run Dashboard.cmd and select **Scorecard**. Check the snapshot times and warnings. The page reads the main ledgers and their matching research snapshots. A timestamp shows when data was saved. It cannot confirm that a process is still running. Use Check.cmd for local diagnostics.

## Initial audit · 29 December 2026, 15:48 EAT

| Closed paper trades | Exits | Wins | After costs, USD |
|---|---:|---:|---:|
| Crypto | 107 | 1 | −59.29 |
| Markets | 54 | 25 | −1.36 |
| Gold within Markets | 11 | 7 | +0.71 |

Crypto closed trades lost $27.21 before modeled execution costs. Slippage added about $10.69 and fees $21.39. The scorecard reverses the 0.05% per-side slippage from the fill prices and independently reconciles each net result with 0.10% fees per side. The dashboard already corrects 40 legacy short records. Adding another fee to those adjusted results would double count it. Reconstructed pre-cost values use the worker's stop and gap assumptions. They are not historical executable quotes.

* All 107 entries were within 13 seconds of the new bar. Signal flags use the previous completed bar. Timely processing does not show whether the moving average lagged the price move. Historical fill records alone cannot establish that a different entry time would have won.
* The trend strategy enters on a new EMA 50/200 alignment with price. The 20-bar efficiency label is a separate measure. 72 of 81 closed trend entries were marked Range. They lost $37.71. All 81 trend exits lost money. Skipping those 72 would still leave losing trades and could change which positions were available.
* M1 had 26 stops among 45 closes. Only five were positive before costs. The remaining exits were 16 EMA reversals and three 10-bar lows. M1 remains enabled as requested.
* The original Markets study was long-only and held separate positions per strategy and timeframe. The main account allowed both directions, one position per instrument, 5% total exposure and 2% per group. Of 326 closed original-study trades, 24 matched closed main trades to the second. Both earned $2.25 on those entries. The other 23 comparable main trades earned −$2.86, including 21 shorts. Seven older main exits fall outside that comparison. This does not establish that removing portfolio caps would improve results.

## Review procedure

1. Prioritize original signals, original with trailing stops and EMA 20/50. Check gold separately. The long-only original signals are the benchmark. Keep the main and study totals separate because studies reuse quotes and have different exposure.
2. Compare immediate versus delayed selection using the same resolved signals. Compare one-bar and chosen exits only where both are recorded. Older accepted signals can lack paired records. Forecast windows overlap and do not represent account profits.
3. Review starts with entries from 29 December 2026 at 16:00 EAT. Only closed outcomes from prior Kampala entry dates count. The first date is partial. Open outcomes can change earlier date totals. The earliest three-date review is 1 January 2027, subject to sample size.
4. Observe until at least 30 closed entries across three dates. Flag a negative lifetime net after 30 exits for investigation. Review retirement for losses on every sampled date. Review promotion only for positive results and higher profit per exit than the original study on every sampled date, with at least 30 control exits overall. These deliberately simple screening thresholds are project choices. They do not correct for multiple testing, unequal exposure or correlated trades.
5. Before any adoption, inspect open positions, drawdown, costs, exposure, short versus long composition and independent follow-up sessions. No automated promotion, retirement or new background process was added. Existing studies continue gathering evidence. A missing or older local comparison can be refreshed with Dashboard.cmd until the next normal worker restart.
