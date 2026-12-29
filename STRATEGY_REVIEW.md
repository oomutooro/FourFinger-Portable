# Entry quality review · 29 December 2026

## Comparing entries

Open Intelligence → Parallel tests. Reset filters for all instruments, or select XAUUSD and a timeframe. The last decision columns show the first rejection on the latest evaluated bar. Both new rules branch directly from Four EMA trend. Confirmed trend remains a separate comparison.

1. **EMA momentum** requires the existing four-EMA setup plus a MACD (12, 26, 9) histogram in the trade direction. Wilder RSI (14) must be strictly between 50 and 70 for longs or 30 and 50 for shorts.
2. **Guarded breakout** requires EMA momentum plus a close beyond the preceding 20 highs or lows. At least 12 of the latest 20 candles including the signal candle must close in the trade direction relative to their opens. A losing stop or losing trailing stop pauses that direction on the same symbol and timeframe for three bar lengths from exit. A winning trail doesn't trigger the pause.

Both use identical simulated sizing, costs, stops and exits to Four EMA trend. All three require fresh quotes and completed candles. Primary trading, M1 settings, exposure limits and the other studies are unchanged. No external orders or model downloads are involved.

The first local screen examined up to 40 recent signal bars per available series with at least 55 candles of history. Of 4,560 non-crypto observations, 820 met the baseline, 421 passed momentum and 92 also passed breakout. Of 360 crypto observations the counts were 14, 10 and 1. These overlapping observations exclude execution checks, cooldown and position occupancy. They measure selectivity only.

Dashboard totals cover different start dates. For a fair review use the closed ledgers in trial/forward-crypto.json and trial/forward-markets.json. Within each source include only signals at or after qualityStart, compare the same symbol, side, timeframe and cutoff, and report open positions separately. Compare net return per closed trade and total net P&L, loss streaks and sample counts. Keep the settings fixed while collecting new observations. Sparse or overlapping examples can be misleading.

## Source review

| Project and file reviewed | Decision |
|---|---|
| [Freqtrade protections](https://github.com/freqtrade/freqtrade/tree/develop/freqtrade/plugins/protections) | Adapted the pair and direction controls in StoplossGuard and time lock concept in CooldownPeriod. The three-bar duration and single losing stop threshold are local choices. |
| [TradingBot SimpleMACD](https://github.com/ilcardella/TradingBot/blob/HEAD/tradingbot/strategies/simple_macd.py) | Kept its MACD parameters. Used histogram direction with our EMA setup so a fresh MACD cross need not coincide with the break. Its backtest method was unfinished in the reviewed file. |
| [Quant Trading Bot](https://github.com/Ramesh1Bafna/quant-trading-bot) | The repository root showed assets, README and an obfuscated web page. No reproducible strategy found. No execution or installer used. |
| [Intraday breakout configuration](https://github.com/jahanzaib-codes/intelligent-intraday-breakout-trading-bot/blob/HEAD/config.py) | Adapted the 20-bar window and 60% candle threshold for both directions. The referenced src/main_bot.py was unavailable. No validated classifier or comparable volume across all local feeds, so omitted those filters. |
| [Polymarket scanner](https://github.com/jahanzaib-codes/polymarket-prediction-arbitrage-bot/blob/HEAD/scanner.py) | Its bundle threshold assumes complementary settlement outcomes. Those mechanics do not apply to directional gold, stock, forex or crypto positions. Retained our executable-price cost checks. |
| [FlyTrader signal](https://github.com/sngx762/fly-trader/blob/HEAD/pinescript/fly_signal.pine) | Adapted RSI overextension limits from its EMA signal, with directional midpoint checks. No neural learner or webhooks imported. |
| [AutoTradeBot](https://github.com/TellerInertia/AutoTradeBot) | The README directs users to a password-protected executable. The described grid and averaging features would change exposure. No binary downloaded or run. |
