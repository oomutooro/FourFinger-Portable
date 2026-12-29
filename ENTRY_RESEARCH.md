# Compatibility review · 29 December 2026

These are locally implemented research rules. No third-party installer, trading key, exchange client or model was added. The source links point to upstream projects and may change.

| Reference reviewed | Useful idea and local decision |
|---|---|
| [ApexAlgo capital pools](https://github.com/Stenvro/ApexAlgo/blob/HEAD/backend/engine/capital.py) | Keep actual capital and overlapping tests separate. Only the main account enters the ranking and daily realized balance. The forecast totals do not represent deployable capital. |
| [MT5 bot settings](https://github.com/soladdev/mt5-trading-bot/blob/HEAD/src/mt5_bot/settings.py) | Use per-instrument risk and volatility context. Retain the worker's ATR controls and compare movement against instrument-specific costs. No borrowed gold allocation or stop multiplier. |
| [Hyperliquid trade mirror](https://github.com/soladdev/hyperliquid-copy-trading-bot/blob/HEAD/src/core/trade-mirror.ts) | Apply the duplicate-event principle to candle timestamps. Persist pending comparisons across restarts. No wallet copying. |
| [Markov-Polo backtest](https://github.com/JoaoSilvaIT/Markov-Polo/blob/HEAD/hyperliquid-bot/src/backtest.rs) | Use prior channel boundaries, explicit costs and time-ordered observations. Order-book imbalance requires depth data missing from these snapshots. |
| [Forex bot validation](https://github.com/soladdev/forex-trading-bot/blob/HEAD/docs/research/validation.md) | Separate archive exploration from new observations. Freeze exit choices before future prices arrive. Report negative results. This does not replicate the repository's full model validation. |
| [OKX two-stage orchestration](https://github.com/oficcejo/okx-2pa-agent-web/blob/HEAD/pa_agent/orchestrator/two_stage.py) | Separate the movement estimate from conflict and price-level checks. Reject late observations. No AI service or live execution permission. |
| [Predict.fun project](https://github.com/0xalberto/predictfun-trading-bot) | Its README and package describe paper and live workflows. The listed paper and imbalance TypeScript files were unavailable during review. Retain an isolated paper ledger. Binary settlement and pre-signed orders do not fit this portfolio. |

## How to interpret disagreement

A lower-candle vote may disagree with one of the primary strategies. In that case the new selector abstains and its fixed-horizon controls continue recording. The existing account and the nine earlier research rules retain their own instructions. Never add the control and selected results to primary P&L.

Use the same-entry column in the archive to isolate holding time. Compare the selected column with the all-window one-bar result to see the combined effect of filtering and holding. Both comparisons use overlapping observations, assume fills, and omit financing. Review new, unseen outcomes before drawing conclusions or changing account settings.
