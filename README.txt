Four Finger V2 - Windows x64 paper trial
This folder contains the intraday worker, five simulated crypto accounts, one independent multi-asset paper portfolio, local dashboard, history and a private Python runtime. It has no broker execution. If paired, keep trial/telegram.key private.

On the source PC, run Handoff.cmd in the original 4_finger folder immediately before copying. It pauses the original task and replaces FourFinger-Portable.zip with the last saved state. Rollback on source: ResumeHere.cmd, only after stopping the destination. Never run both copies.

Extract All to a short writable local folder such as Documents\FourFinger. Do not run inside ZIP. Use Install.cmd as your regular Windows account. Requires permitted scheduled tasks and internet access. Leave Windows awake and signed in (locking is fine). No Python setup required. The watchdog checks every five minutes until the deadline. No administrator rights requested. Follow your workplace software policy.

Dashboard.cmd opens local results. Check.cmd validates the saved books. Stop.cmd pauses without liquidation. Start.cmd resumes. PairTelegram.cmd is optional and requires a separate pairing on this machine. The Windows task name is FourFingerPaperWeek. Keep the installed directory in place. Never extract an older checkpoint over a running copy.

After a Windows restart, sign in and run Start.cmd to resume without waiting for the next scheduled check. It reuses the matching task and checks that both scanners saved fresh checkpoints since launch. If the worker is already healthy, the dashboard opens immediately. If startup stalls, keep the task result and scanner status shown in the window for diagnosis.

The trial uses the original wall-clock deadline, not seven new days. Time offline counts. Missed signals are not replayed. After long gaps, stop handling has only the most recent 450 one-minute bars. The worker cannot monitor positions while offline. If expired before installation the dashboard is read-only. Results are simulated, not live orders.

Current settings and reviews

The main paper accounts simulate long and short entries. M1 is enabled in the main crypto account. The nine parallel studies cover M5, M15, M30 and H1. Primary crypto treats news as advisory. The separate parallel crypto studies still block entries on a news veto. Historical tests and the evidence gate are long-only. Instruments without archived candles can still participate in the current paper tests.

For a guide to the bots, the Inside the candle dashboard, rolling predictions and staged entries, see BOT_GUIDE.md. Open Intelligence, then Parallel tests. The new scores observe the worker without changing primary decisions.

For a local-time report on completed trades, change both timestamps in this example. The start is inclusive and the end exclusive. Both workers must have saved checkpoints through the end time.

    .\runtime\python.exe -B trial\session_review.py 2026-12-28T16:38 2026-12-29T08:53

The trade export includes originally recorded and fee-corrected P&L. Older crypto short fills missed a 0.10% entry fee. Current equity and trade reports include both fees. Earlier saved equity chart points, risk checkpoints and original closed records remain unchanged. The review in trial\reports\20261228-1638_20261229-0853 covers the first overnight session.

Markets - gold, forex and stock CFDs

Dashboard.cmd opens Markets with gold (XAUUSD) selected. The instrument selector and market scanner cover four metals, seven major currency pairs 19 US stock CFDs, six Asia-Pacific instruments and two European instruments. Biquote supplies indicative bid/ask quotes and midpoint candles from its broker feeds. The equity instruments are contracts for difference. The local simulation makes no orders, account requests or use of leverage. The existing Telegram summaries cover the crypto trial only.

In Paper activity turn on Follow activity to move the chart to the latest matching decision. Select Trades to follow only entries and exits. Selecting a symbol or timeframe manually turns following off. Use Check.cmd to validate all six paper accounts.

The paper worker polls quotes about once a minute. It requests new completed M5, M15, M30 and H1 candles for active instruments. Some symbols have no fresh quote while markets are closed. Current checks count available instrument, timeframe and strategy combinations, up to 1,216 directional checks. New checks count rules evaluated for the first time on each closed bar. A zero between candle closes is normal. Click a decision or a near setup to inspect its current chart. The chart shows 64 completed candles (32 on a narrow screen), EMA 5, 8, 20 and 50 and the latest quoted midpoint. B, S and x mark recent decisions after the associated candle closes.

Pullback, MACD, Range reversal and Squeeze run independently on the new portfolio. Each requires all three displayed conditions. A 2/3 score measures rules met, not the probability of profit. On a simultaneous signal the scanner considers lower estimated spread and slippage relative to ATR first, rotating strategy priority on ties. A position can only be held once per instrument. BTC direction filters crypto entries. Markets has its own session and cost checks.

The new portfolio starts at USD 10,000 and ends at the existing trial deadline. Entries use fresh quotes up to 75 seconds old and a decision window of 90 seconds after the candle boundary. Stock CFD entries require a US weekday session from 09:30 to 16:00 New York time, accounting for the year-end holidays in this trial. The chart can include out-of-hours CFD prices. Entry checks reject high costs, late signals and prices that have moved more than one 14-bar average true range (ATR) from the signal close.

Buys use ask and sales use bid with 0.01% adverse slippage per side. The model excludes financing, dividends, taxes and broker commissions. Positions use fractional units. Adaptive sizing starts at up to 1% of equity, reduces exposure during weak results, and requires repeated net gains before allowing larger trades. See POSITION_SIZING.md for the stake tiers, risk limits and replay. A 3% daily loss pauses entries until the next UTC day and a 10% drawdown halts the book. The initial stop is two ATR against the position and the target three ATR in its favor. Strategy exits and a 12-bar elapsed time limit also apply. Stops and targets use sampled bids for longs and asks for shorts, so gaps, feed outages and intraminute moves can cause missed levels and larger losses. The trial closes remaining paper positions at the last saved exit quote. Results are experimental.

Markets runs inside the existing scheduled worker and shares its start, pause and expiry controls. Its checkpoint is trial/markets.json and its independent dashboard snapshot is trial/markets.js. Keep both with the trial when moving this folder. If needed, check trial/markets-errors.log. The public data API is documented at https://biquote.io/docs/ and https://biquote.io/stocks.

Analysis and Bot flow

Select Analyze on Markets or use the Analysis tab. Pick a market and a period from 5 minutes to 1 day. The price beside the selector is a quote. The chart and indicators use completed candles, with the close time shown above the chart. Re-analyze recalculates the latest saved data. A new candle appears only after it closes and the worker receives it. The 4-hour and daily charts are for context only.

Toggle the 20- and 50-bar averages and support and resistance lines. Zoom or expand the chart to inspect a setup. Up to three levels per side come from recent swing highs and lows with two completed candles on each side. The list below the chart includes levels outside the visible price range.

Open Bullish and bearish factors to see the votes from the two averages, MACD and RSI. A lead of two or more gives a directional label. Otherwise the reading is Mixed. No score predicts a profit. Headlines come from Google News by topic, with a separate search for gold. News and longer-term charts refresh independently of position checks. The analysis does not change the entry or exit rules.

Bot flow shows the Markets worker in six stages. Select a stage for details. Use Replay, the slider or the bars to review up to 60 recorded scans, including those with no trades. Select Recent decisions to see entries, blocks and exits across scans. Latest resumes following the worker. Replay only reads the saved results.

Strategy intelligence

The entry cost check

Markets and Crypto bots show how much price movement a proposed long entry needs. Break-even is the rise required for the exit proceeds, after sell costs, to recover the entry outlay including buy costs. The estimate holds the bid/ask spread constant. Each basis point (bp) represents 0.01% of the midpoint. Available room equals the movement allowance less any upward move since the last closed candle. A price decline adds no extra room.

The paper experiment requires available room of at least twice the estimated break-even move. This leaves a buffer for unfavorable moves. The allowance uses one ATR for Markets and two ATR for crypto, based on the last 14 completed bars. These are experimental settings. ATR describes historical volatility and cannot predict direction. Existing stop, exposure, evidence, session, freeze and time checks remain in force. A cost rejection never prevents an exit.

Markets uses the observed bid and ask plus 0.01% slippage on each side. Crypto uses 0.10% fees and 0.05% slippage per side plus a 0.02% estimated full spread for screening, because its candles contain no bid and ask. The spread reserve is not debited from crypto fills. Position and cost accounting are unchanged. Price movement estimates in Markets and Crypto bots update with the latest snapshot. An actual blocked decision keeps its reason in the activity feed.

The Intelligence comparison replays the original rules and the cost filter separately on identical saved candles. A skipped trade can leave room for another signal. The two tests can have different numbers of completed trades. M1 tests are research only. The strategy table uses screened historical results. All paper results remain visible. Select Filtered paper for positions opened under this cost filter. Only these closed trades count toward the current evidence minimums.

For details about the separately reviewed Solidity example, see BOT_COPY_REVIEW.md. The paper bot does not import it.

Using the comparisons

Open Intelligence for gold, or press Reset filters to compare all seven strategies. Choose a market, instrument, timeframe, entry condition or strategy. Select a heatmap cell or evidence card to inspect the underlying trades. Historical tests and actual paper exits have separate columns. Each net return divides the result after costs by the capital committed to that trade. Open positions never enter the averages. The method panel lists the available testing period for every series.

Review M1 isolates the one-minute account. Its cost panel reverses the simulation's recorded buy and sell slippage to estimate the price move before fees and slippage. The difference from recorded realized P&L is the cost impact. Displayed dollar amounts round independently. M1 still supplies prices to the longer timeframes and monitors existing exits. M1 entries are enabled in the primary account and must pass the cost and risk checks.

The entry label compares the net price change over the last 20 completed moves with the sum of their absolute changes. Ratios at or above 0.30 give Rising, at or below -0.30 give Falling, and the rest give Range. Earlier trades can use inferred labels from the 21 closes preceding entry. Unknown conditions stay outside the evidence screen.

The screen requires at least 30 completed historical tests and 10 closed paper trades across at least 3 distinct UTC entry days for the same instrument, timeframe, strategy and entry condition. These are review thresholds, not statistical proof. On active crypto timeframes, sufficient evidence blocks an entry if either mean return is zero or negative. Positive evidence cannot increase the normal order size or override another risk check. Missing or insufficient evidence leaves normal sizing in place. The screen is informational for the separate Markets portfolio.

History is frozen before each portfolio's start. Independent simulations enter at the next open after the signal. They exclude simultaneous account limits and news and use bar extremes for stop and target checks. A simultaneous stop and target counts as a stop. Market history uses a 0.02% assumed full spread plus 0.01% adverse slippage per fill. Crypto includes the BTC filter, 0.10% fees and 0.05% slippage per side. Earlier EMA history and intrabar execution can differ from the paper worker. Test periods vary and the shortest histories can cover only a few sessions.

Keep trial\history and trial\backtest_data.js with the experiment. The worker reads the report without executing it. The following commands are optional. The first requests missing data from the public feeds. A rolling window may no longer contain the original pre-trial period. The second uses the local cache to rebuild the report offline and replaces it only on success. Reload the browser after a rebuild.

    .\runtime\python.exe -B trial\history.py
    .\runtime\python.exe -B trial\backtest.py

Parallel tests on incoming prices

EMA momentum and Guarded breakout started separately on 29 December. Both use the Four EMA trend study as a baseline. See STRATEGY_REVIEW.md for the rules, repository review and comparison limits. Reload Dashboard.html if it was already open before the worker update.

The seventh study, Confirmed trend, starts separately on 29 December. It uses the four EMA setup and trailing exits. M5 requires confirmation from M15, M15 from M30, M30 from H1, and H1 from M30. The companion EMA 20/50 order and five-bar EMA 50 slope must agree. The signed change over 20 bars must cover at least 30% of the path in the trade direction. A close more than 1.5 ATR from EMA 20 is excluded. These are experimental settings. Compare studies over the same exit window using session_review.py.

Parallel tests also shows the first recorded rejection reason per main account decision. Crypto retains the last 100 decisions per timeframe in the dashboard. Markets retains the last 400 events overall. The windows differ. Block counts exclude candles with no setup.

Analysis searches Google News every 15 minutes for recent public Exness headlines, checks the publisher domain, and matches instrument codes or gold and silver names. Matches are for review only. No signed-in Exness or Trading Central account is connected.

Select Intelligence, then Parallel tests. Gold is the default. Reset filters shows all instruments. Select Inspect under a chart for the corresponding instrument and timeframe. Parallel tests follow the market, instrument and timeframe filters. The main summary cards still refer to the primary accounts. Select Rule tests to see the separate historical simulations.

The worker keeps testing with the dashboard closed. It shares the existing start, pause and expiry controls. Keep Windows awake, signed in and connected for new observations. Check.cmd reports progress and validates the two study checkpoints. Keep trial\forward-markets.json and trial\forward-crypto.json with the portable installation. The worker stores open and closed positions there, plus the last 16 events per series. The dashboard lists up to 60 of those recent events. The primary accounts, their notifications and their strategy evidence exclude the study transactions.

Each study starts flat and trades only after a new candle closes. Existing candles initialize the indicators. M1 continues to supply crypto marks but never gets a study entry. Each original strategy has an independent long-only slot per symbol and timeframe, with a second copy testing a trailing stop. Three more studies trade long and short on EMA 5/8 crosses, EMA 5/8 crosses with trailing stops, and EMA 20/50 crosses. A cross exits on the opposite ordering and may reverse on a fresh signal.

The sixth study tests trend continuation. A short requires EMA 5 below 8, 8 below 20 and 20 below 50. EMA 50 must be lower than five completed bars earlier and price must close below the previous candle low. A long reverses these tests. A reversal in the fast EMA order exits the position. The study can enter an established trend without waiting for a new crossover. This is a test of a rule, not a forecast or a loss recovery system.

Each simulated position has $100 of reference exposure. Short entries sell at the bid and buy back at the ask, with adverse slippage and applicable fees. For crypto the observed mark substitutes for both sides and the spread reserve applies only to screening. The cost screen accounts for the direction of price movement. Markets uses actual snapshot spreads and converts quote-currency results to USD. The tests check fresh data, late scans, stock sessions and primary risk pauses. Crypto also checks news and requires BTC above its EMA 200 for longs or below it for shorts.

Initial stops are two entry ATRs away. Markets also uses three ATR targets and a twelve-bar time limit. Trailing and four EMA tests tighten stops using completed candles that began after entry, adjusting candle extremes for half the observed spread. Stops and targets use the next observed executable side, so gaps or missed prices can change losses and gains. At expiry any remaining positions close at the last saved mark. Overlapping tests omit account caps, evidence-based allocation, borrow costs and financing. No short availability is assumed for any real account. Use the averages to compare tests, not as portfolio returns.

EMA charts and historical strategy experiments

Markets, Analysis and Crypto bots show exponential moving averages over 5, 8, 20 and 50 candles of the selected timeframe. Select the EMA strip to hide or show the lines. The strip reports the most recent confirmed 5/8 crossover in the available window. Hover for its local close time. Crypto excludes the forming candle and uses the worker's longer history for EMA 20 and EMA 50. Each EMA applies a weight of 2 / (period + 1) to each new close. Chart and historical replay windows can have different starting prices. The optional SMA 20 and SMA 50 lines in Analysis are simple averages and start hidden.

Open Intelligence and select EMA watch to sort by latest crossover. Select an instrument to open its chart. Reset filters covers the active timeframes across markets. Review M1 shows the one-minute timeframe separately. The feed and cost columns describe the latest snapshot. An upward crossover alone never submits a paper order.

Rule tests compares the current cost-screened rules with alternatives on the same cached history. Select a rule to see its definition, later results by market and individual later trades. The EMA 5 above 8 filter keeps the existing strategy signals. The standalone crossover enters after a move from at or below EMA 8 to above it and exits on the reverse transition or a protective exit. Select All strategies to see these standalone tests. Cross + EMA 50 requires the close above EMA 50 and EMA 50 above its value five bars earlier. Cross + trail is exploratory and was added after reviewing the first results.

The first 70% and final 30% of simulated bars in each series start with no positions. Indicators use earlier completed candles across that boundary. Signals act at the next open. The trailing stop only tightens and uses completed highs from the entry bar onward, minus twice the ATR at entry. Changes take effect on the next bar. Period end closes all remaining positions at the last available close, charging exit costs. The main historical table instead runs continuously and excludes unfinished trades, so counts can differ.

Each trade has equal weight in the average. A high-volume market can dominate it. Comparisons reuse the same history, overlap across timeframes and omit account-level limits. They estimate neither portfolio returns nor future profits. These experiments leave the paper rules, sizing, open positions and M1 freeze unchanged.

To rebuild after updating the baseline, run the following offline command. It verifies the original replay against trial\backtest_data.js before replacing trial\experiment_data.js. Reload the dashboard after a successful run.

    .\runtime\python.exe -B trial\experiments.py

Watching the crypto bots

Open Dashboard.cmd and select Crypto bots. The dashboard reads the active local snapshot every five seconds. The worker normally publishes once a minute, so prices stay still between scans. A stale warning means the last checkpoint is more than 150 seconds old or the clock is out of sync. The dashboard refresh button only rereads the snapshot.

Follow activity moves the chart to the latest matching trade or blocked signal. Use Trades or Blocked to narrow the feed. Selecting an event, pair or timeframe pauses following. Turn it back on with the switch in Bot activity.

The chart shows up to 64 recent candles (32 on narrow screens). Hover for prices and event details. B marks a simulated buy, S a sale and x a blocked signal. Older events can fall outside the visible candles. The price and percentage use the latest one-minute mark and the prior closed candle. The rightmost candle is still forming.

Strategy checks show which entry conditions passed on the last closed candle. New entries are evaluated once per candle for each pair and timeframe. Open positions are checked on each usable scan. An entry setup can still be blocked by risk limits, news, the BTC filter or other rules. The scanner covers the ten pairs for the selected timeframe. Crypto results contains equity, strategy totals, exits, signals and news.

Development checks

Open the entire FourFinger-Portable folder in VS Code. If a different Python interpreter was previously selected, use Python: Select Interpreter and choose runtime\python.exe. The local settings and pyrightconfig.json resolve the trial modules and the bundled packages. The worker generates trial\snapshot.js and trial\markets.js on every scan. Edit the source modules instead of those snapshots.

From the project folder, run the offline tests with the bundled Python and, for the dashboard tests, Node.js with node:test support.

    .\runtime\python.exe -B -m unittest discover -s tests
    node --test tests/dashboard.test.js tests/insights.test.js tests/strategy_stats.test.js
