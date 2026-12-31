# Four Finger Portable

Windows x64 paper-trading dashboard, strategy research and a portable checkpoint. All account values, positions and results are simulations. No broker order routing is enabled.

**This repository is public.** Anyone can download the published strategy code, simulated positions, signals, reports and market observations. Only the office PC runs the scanners. The main branch contains periodic full checkpoints.

## Monitor from anywhere

**[Open Four Finger on your phone](https://oomutooro.github.io/FourFinger-Portable/)** in Chrome. Choose **Install** if offered, or use the browser menu and **Add to Home screen**. The read-only app needs no broker login, GitHub account, or local worker. [Setup, troubleshooting and January 4 review](MOBILE.md).

The office task sends **public numeric paper summaries** every five minutes to the separate [monitor-data branch](https://github.com/oomutooro/FourFinger-Portable/tree/monitor-data). Inspect both scanner times in the app. The full dashboard, trade logs and studies on main update only when a checkpoint is published. Leave the office PC powered, online, awake and signed in through the trial. Locking Windows is fine.

## View the work computer's data at home

1. On Windows with Git installed, open PowerShell in the parent folder where you want the project.

   ```powershell
   git clone https://github.com/oomutooro/FourFinger-Portable.git
   cd FourFinger-Portable
   .\runtime\python.exe -B checkpoint.py
   .\Dashboard.cmd
   ```

2. Use **Dashboard.cmd** to view the saved charts. A stale timestamp is expected when viewing an older published checkpoint. **Do not run Install.cmd or Start.cmd on a viewing computer.** They start an independent worker.
3. After the work computer publishes another checkpoint, double-click **RefreshHome.cmd** in the home clone. It fast-forwards, checks the saved files and opens the dashboard. It stops if you have local tracked changes. Keep a separate clean clone for viewing.

Without Git, use **Code → Download ZIP**, extract the entire ZIP to a new folder and open Dashboard.cmd. Download a new ZIP for each update. [Daily reports](trial/reports/daily) can be read directly on GitHub.

## Publish another snapshot from the active computer

Use **PublishCheckpoint.cmd** on the computer collecting data. You need Git and write access to this repository. Confirm only when the data is suitable for public release. An active worker can continue scanning while a copy is captured. The script checks the saved data, stages only the approved checkpoint files and dated daily reports, commits and pushes main. It does not package new code or arbitrary local files. The two scanners save independently, so their times may differ. Look for both timestamps and the published commit ID.

Full checkpoints are manual. If a push fails, the local commit may still exist. Inspect `git status` and `git log -1`. Resolve access or divergence before trying again. Never force-push over an independent run. Use `git push origin main:main` for the main project. The phone publisher handles its own isolated branch. Do not push all branches, local history, logs, credentials or OneDrive conflict copies.

## Move the worker to the other computer

1. On the active computer run `.\PhoneMonitor.ps1 Stop` from PowerShell if publishing. Run Stop.cmd, verify the task is paused, then run Check.cmd and PublishCheckpoint.cmd. Confirm the push succeeded. Leave that worker paused.
2. At the destination refresh the clean clone or extract a new ZIP. Compare the two timestamps printed by `runtime\python.exe -B checkpoint.py` with the source. Check.cmd validates the paper ledgers. The dashboard may be stale until the new worker starts.
3. Only after the previous worker has stopped, use Install.cmd on the destination. Pair Telegram separately if desired. The pairing file is Windows-user-specific and excluded. A historical delivery status in a snapshot is not a local pairing.
4. Before switching back, repeat the pause, publish and refresh process in reverse. A machine-local process lock cannot prevent a second PC from running another copy. The trial retains its original expiry, **3 January 2027 at 19:48:51 EAT**. Time offline counts. No missed signals are replayed.

## Included data and documentation

The [dashboard guide](UI_SOURCES.md) covers the chart controls, activity filters, mobile navigation, component sources and bundled licenses.

Use **Scorecard → Position sizing** to see how much equity each trade uses, how much it could lose at its stop, and whether adaptive sizing beat an equal-dollar comparison. The [sizing guide and replay](POSITION_SIZING.md) cover gold, the other Markets instruments and all five crypto accounts.

Use **Scorecard → Net profit after costs** for the [entry calculation and profit protection rules](NET_PROFIT.md). The charts show buy and sell estimates per $100. The Scorecard uses the proposed trade size.

The [gold priority and capital protection guide](GOLD_PRIORITY.md) explains the 30 December paper-worker changes, the remaining experiments and how to evaluate new entries separately.

Use **Dashboard.cmd → Scorecard** for the [strategy performance audit](STRATEGY_AUDIT.md). It separates main account results, independent simulations, forecast comparisons and decisions that need review.

Open **Dashboard.cmd → Strategy experiments → Parallel tests → Quant risk replay** to compare original, adaptive and fixed simulated sizes. See [the method and first results](QUANT_REPLAY.md).

| Location | Purpose |
|---|---|
| [Operator guide](BOT_GUIDE.md) | Chart zones, minute scans, market conditions, lifecycle and timing tests |
| [Windows operation](README.txt) | Trial management, limits and development checks |
| [Strategy research](STRATEGY_REVIEW.md) and [compatibility notes](ENTRY_RESEARCH.md) | Model assumptions and decisions |
| [TradingView indicator](trial/FourFingerZones.pine) | Optional chart overlay |
| `trial/state.json`, `trial/markets.json` | Main simulated accounts and current positions |
| `trial/forward-*.json`, `trial/learning-*.json` | Independent experiments, pending observations and outcomes |
| `trial/snapshot.js`, `trial/markets.js` | Published data loaded locally by Dashboard.html |
| [CSV exits](trial/closed.csv), [crypto decisions](trial/signals.csv), [reports](trial/reports) | Audit and analysis |
| [Archived candles](trial/history) | Frozen research datasets, not a complete tick history |

The source-only Solidity review refers to an unconnected third-party file omitted from the distribution. Windows runtime components retain their bundled license notices. The private pairing file, caches, task locks and machine-specific duplicates are excluded. Review any new files before publishing.

## Verification

From the project folder, run the following checks. Node.js is only needed for the JavaScript tests.

```powershell
.\runtime\python.exe -B checkpoint.py
.\runtime\python.exe -B manage.py Check
.\runtime\python.exe -B -m unittest discover -s tests
node --test tests/*.test.js
```
