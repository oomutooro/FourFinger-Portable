# Four Finger operator guide

## Minute scans and price zones

The primary strategies wait for completed candles. The crypto M1 book can enter each minute. Other frames normally decide once per M5, M15, M30 or H1 candle. An eligible quote may arrive a little after the boundary. The worker checks existing positions on each usable scan.

Markets, Analysis and Crypto charts show a green buy band and red sell band. Select the strip below the chart to hide or restore both. The low and high of 20 completed candles anchor the bands. Each extends 0.35 of the simple 14-bar average true range inward, with an indicative stop 0.5 ATR outside the extreme. These reference levels update each bar. An existing position’s stop remains separate. M1, H4 and daily overlays are visual only for this experiment.

Under Intelligence → Parallel tests → Zone turns, a separate paper test watches M5 through H1. It needs two consecutive fresh midpoint samples inside the same band during the same candle, turning up for a buy or down for a sale. It ignores gaps over 150 seconds. The simulated fill must remain inside the zone and have more room to the opposite band than to the stop. Stock hours, risk pauses, cost checks, crypto news and Bitcoin direction still apply. One position per symbol, one attempt after a fill per bar. Frames are checked shortest first. Entries use $100 simulated notional with modeled costs and never affect the main accounts.

The original stop and target stay fixed. Stops, targets, risk and a three-bar time limit are checked on sampled quotes, so intraminute movements may be missed. The wait comparison uses the first timely quote at the next boundary with the same exit. It excludes positions that ended before the boundary and samples with long gaps, so check the matched count before comparing. It measures price timing, not whether the original strategy would have entered.

For TradingView, paste the contents of [FourFingerZones.pine](trial/FourFingerZones.pine) into a blank Pine Editor indicator and add it to a chart. It plots levels only. Feed differences and inputs can change levels. It does not connect to the worker.

The goal is to improve entries after costs while keeping exposure controlled. Start with XAUUSD under **Intelligence → Parallel tests**. Select a timeframe or reset filters to see all instruments. Choose **Markets** or **Crypto bots** for actual paper decisions. No broker orders are sent.

## Entry quality and daily review

The Entry quality panel is a separate forecast experiment. Its decisions never override a primary trade, change a stop, or increase the size of an order. The older one-candle forecast requires a non-flat parent. This comparison needs a directional lower vote and twelve consecutive, timely future closes, so its sample counts differ.

1. **Move estimate.** For each horizon, measure signed close-to-close returns following candles pointing in the proposed direction within the last 60 completed bars. Require ten historical examples without time gaps. This estimates continuation, not a calibrated forecast based on lower votes. Compare the mean in basis points with the estimated cost of immediately closing a $100 entry at the current quote. One basis point equals 0.01%.
2. **Exit choice.** Select the largest mean above cost among 1, 3, 6 and 12 bars, breaking ties toward shorter holds. Freeze the choice at entry. All four fixed exits and the selection are scored only after the twelfth bar. Discard the whole pending window if any intermediate observation is missing or late. Timing limits are 45 seconds for crypto and 90 for Markets. A skipped selection contributes zero per window. Net per window therefore reflects both exit timing and participation.
3. **Price levels.** Use the previous 20-bar high and low plus five-bar swing points confirmed by two closed bars on either side. Show the nearest overhead resistance and underlying support. The proposal abstains if any active strategy points against it, or if a known level in the trade direction is closer than the estimated move. A missing level means no known barrier. Agreement is not required. Indicators share prices and do not provide independent evidence.
4. **Main ranking.** For each instrument and timeframe, use closed primary trades only, combining longs and shorts. Sort by realized net P&L divided by summed committed capital. Groups with at least ten exits spanning three entry days appear first. This is a review threshold only. Open trades and parallel studies never enter that ranking.
5. **Daily report.** Open the links under the ranking or browse [daily reports](trial/reports/daily). Each account refreshes its own current report on publication. Days use Kampala time and main trades are attributed by exit time. Research outcomes appear on the day the twelve-bar comparison completes. Skipped profitable forecasts are hypothetical missed opportunities, not orders the account could necessarily have filled. Prior dates may predate forecast collection.

Run `runtime\python.exe -B trial\entry_lab_replay.py` to regenerate the [archived comparison](trial/reports/entry-lab.md). This replay uses the next open and subsequent closes with an estimated spread. Forward tests instead use observed quotes with estimated crypto spread. See [repository notes](ENTRY_RESEARCH.md) for decisions about compatibility.

## Who decides

For a dated read-only review run `runtime\python.exe -B trial\evidence_review.py`. It saves a Markdown report under `trial/reports` with current-day crypto costs, overlapping entry times, legacy short-label checks, main metals results since trial start and separate forward samples. It reads the two published snapshots without changing the worker. EMA checks expire as candles roll out of the snapshot. Keep dated reports for comparison.

| Account | Strategies evaluating the same completed bar |
|---|---|
| Markets | Pullback looks for trend resumption. MACD looks for a momentum cross. Range reversal looks for recovery from an extreme. Squeeze looks for volatility expansion. |
| Crypto | Trend follows price direction. Bounce looks for a recovery or reversal. Breakout looks for a move through a prior level. |

Each strategy can propose an entry independently. They share prices and account controls. Four approvals are never required. Markets ranks simultaneous candidates using costs relative to volatility and rotates ties. Crypto applies Bitcoin direction and its own limits. The main account activity feed shows the actual outcome. The research, signals, strategy, risk, execution and lead labels describe processing stages in one worker.

The nine parallel studies are separate experiments. [Strategy review](STRATEGY_REVIEW.md) explains the newest two. Confirmed trend checks EMA 20/50 and slope on M15 for M5, M30 for M15, H1 for M30 and M30 for H1. This is separate from the new forecast below.

## Strategy review and trade lifecycle

Open **Intelligence → Parallel tests → Strategy review**. Gold is the default. Choose M15, M30 or H1 to compare metals, or reset filters to inspect all symbols. Main trades on M1 appear with that timeframe selected. The pilot began on 29 December and only evaluates incoming signals. All primary strategies, size limits and exits continue unchanged.

### Reading the signal comparisons

Every timely proposal on M5 through H1 receives one hypothetical $100 entry. These are raw strategy signals, not necessarily trades allowed by the primary account. The rows below reuse the same proposals and quotes. Do not sum their results.

| Row | Checks applied |
|---|---|
| Standard | Research cost, session, price, risk, news and Bitcoin checks. No primary portfolio occupancy or sizing. |
| Market conditions | Standard plus directional regime, conflict, continuity, stronger expansion and metal level checks. |
| Protected selection | Adds crypto position overlap and correlation checks. Identical to Market conditions for non-crypto. |
| Without BTC | Repeats the respective comparison without the Bitcoin direction check. Select Crypto to isolate this effect. |

The regime is the signed 20-bar efficiency ratio described below. Trend, MACD and Pullback require an aligned trend. Bounce and Range reversal require a range. Squeeze already requires its original compression and expansion checks. Both Squeeze and Breakout require a directional candle at least one ATR wide. Breakout must clear the previous 20-bar extreme by 0.1 ATR. Opposing strategy votes or gaps in the last 21 bars veto the routed test. This is a research hypothesis, not an established advantage.

Within each protected crypto comparison, each selected symbol is reserved for three bars across all timeframes. The next proposal is skipped if two active positions are already moving with it. Co-movement uses the Pearson correlation of 30 aligned M5 returns, multiplied by both directions, with a threshold of 0.70. Missing history prevents adding to a cluster. Signals are considered in scanner order, so simultaneous selections can depend on order. Each Bitcoin variant has its own reservations.

Metals use confirmed five-bar pivots and channel boundaries. A close through a known level is a break. A reversal within 0.15 ATR of a level is a reaction. The routed comparison avoids opposing reactions and barriers within one ATR of the quote. Session groups use the signal close and local 08:00–17:00 windows in Europe/London and America/New_York with daylight saving. Overlap and other hours are separate. These are analysis windows rather than broker hours.

The signal comparison prices one-bar exits, three-bar exits and a one-bar delayed entry with the same third-bar exit. Costs follow the one-candle model. It excludes stops, targets and portfolio financing. Missing quotes beyond the timing tolerance discard the pending comparison. Skipped net and missed wins use the same three-bar outcome. A hypothetical profitable rejection does not prove an order could have filled. The separate dynamic exit panel now captures a one-bar control on exactly the accepted entries when each 12-bar window matures.

### Reading the lifecycle

The main ledger tracks actual paper fills. Best and worst are observed net excursions from zero including the exit. Sampling can miss intrabar extremes. Exit 1 is the first mark roughly one bar after entry, if the trade was still open. Wait 1 reprices a one-bar delayed entry at equal notional and the actual exit fill. Giveback measures how much better the best earlier mark looked in hindsight. A better delayed entry suggests possible early timing. It cannot prove an earlier entry was available. Supporting and opposing strategies come from the same entry candle. Older positions and observation gaps over 150 seconds are marked partial. Do not use partial records to infer optimal exit timing.

The rolling dashboard reads trial/learning-crypto.json and trial/learning-markets.json via the published snapshots. These independent research files preserve open observations, resolved calls and main trade lifecycles across restarts. They do not update strategy weights or authorize orders. If observations stop, inspect trial/learning-errors.log. The dashboard shows the latest 80 main lifecycles and 40 resolved proposals in the selected scope. Keep the full ledgers for later review.

## Inside the candle

| Forecast for the next candle | Completed candles inside the most recent candle |
|---|---|
| M5 | Five M1 |
| M15 | Three M5 |
| M30 | Two M15 |
| H1 | Two M30 |

Each smaller candle contributes +1 for up, −1 for down or zero for flat. Example: three up and two down predict an up candle next, even if the two down moves were larger. Equal votes abstain. An incomplete set is marked missing. M1 market data runs on a separate background pool every five minutes for fresh symbols. The worker does not wait for those requests. Late data can leave a missing observation. Crypto uses its existing closed M1 data. M1 entries remain exclusive to main crypto.

The panel records each new forecast once. At the very next parent close, open versus close determines the outcome. Flat outcomes count as misses for directional calls. Gaps skip scoring and no outcomes are reconstructed. Lower candle vote is compared with repeating the parent direction on non-tied lower votes. A flat parent abstains. Both agree counts only matching directions. Compare sample sizes alongside accuracy. Different instruments and timeframes overlap. Direction alone does not account for fees, price distance or executable fills.

Strategy signals show pre-risk proposals. A dash means no directional call. Research pick can stay empty even when a strategy signals. The rolling test uses only earlier outcomes, grouped by instrument, timeframe, regime, strategy and direction. It retains 30 outcomes per group. A pick requires at least 10 outcomes across three UTC days, more than half correct, and lower-frame agreement. Three consecutive misses pause that group for three bar lengths. Highest accuracy wins, then sample count and finally strategy name. The worker continues measuring raw proposals during a pause. These experimental thresholds cannot enable, block or resize primary trades.

Regime uses the net change over 20 bars divided by total absolute movement. At least 30% up or down means rising or falling. Otherwise the market is ranging. A candle range at least twice the upper median of the previous 20 ranges overrides the label with Volatile when that median is positive.

## One candle after costs

The new table starts at each source’s Pricing from timestamp. It scores only windows in which the lower vote and parent direction are both nonzero. The agreement and strategy selection rows abstain on some of these windows. Calls count actual simulated choices. Each abstention adds zero to the net return per matched window. One basis point is 0.01% of the $100 test allocation. Compare net per window across rows, then check how many calls each row made. With no calls there is no evidence of an edge.

The first eligible quote after a completed candle supplies the entry. The next consecutive close supplies the exit quote. Late or missing exits are excluded. Markets uses bid and ask plus one basis point of slippage on each side. Crypto adds an estimated two basis points of full spread to the mark, five basis points of slippage and ten basis points of fees per side. Gross measures midpoint movement on the same quantity. This is a forecast diagnostic without account caps, protective exits or financing. Overlapping observations cannot be summed into an account return.

For the separate historical comparison run `runtime\python.exe -B trial\forecast_replay.py` from the project folder. This refreshes `trial/reports/forecast-costs.md` using archived candles and closed Four EMA trend trades. It never changes the trading ledgers. The cooldown replay isolates the effect of excluding same-direction entries for three bar lengths after losing stops, assuming all remaining trades are unchanged.

## Staged entry

New Four EMA trend entries are paired with a calculation starting at half size. At the first later sampled quote at least one entry ATR in profit, the model may add once if the position is staying open. The add is capped at half the starting dollar allocation and half the initial price risk measured to the current stop. Both versions share the same exit and simulated costs. The comparison only counts matched closed pairs, including cases without an add. Gaps and costs can still increase losses. There is no extra order or independent second stop.

## How to review

Compare like dates, symbols and timeframes. Look at sample counts, missed observations, losses and realized results after costs. Avoid promoting an experiment on accuracy alone. The dashboard refreshes snapshots automatically while the scheduled worker is running. After a UI update reload the page. Existing positions from before the comparison started are excluded from staged totals.

Implementation lives in trial/timeframe_review.py, forward.py, world.py and forward.js. Saved forward-crypto.json and forward-markets.json store reviewStart, per-series review scores and rolling history, and scaling totals. The existing checkpoints resume after a restart. The time-limited worker stops at the original deadline. Run the Python and JavaScript test commands listed in README.txt after changes.
