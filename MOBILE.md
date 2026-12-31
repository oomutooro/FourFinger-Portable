# Four Finger mobile monitor

[Open the monitor](https://oomutooro.github.io/FourFinger-Portable/) from any modern browser. It shows the public paper trial. It cannot submit orders, change settings or start another scanner.

## Before leaving the office

- Keep the office computer **plugged in, awake, signed in to Windows and connected to the internet**. Lock it with **Win + L**. The dashboard tab can be closed. Avoid closing a laptop lid if that causes sleep. A reboot requires signing back in. Both Windows tasks run in the signed-in user's session.
- Keep Git and the existing GitHub login available on the office machine. Never put an access token into the app. No inbound port, remote desktop session or public access to the PC is needed.
- The current seven-day experiment ends **Sunday, 3 January 2027 at 19:48:51 EAT**. The temporary publisher can send the final results until **20:03:51 EAT** and is set to expire automatically. This window does not extend trading. The final published report stays available.
- The two scanners and the publisher can stop independently. Check **Scanner updates** for both timestamps. The phone checks on open, return to the foreground, refresh and every five minutes while visible. Allow for caching and network delay. A connected app with an unfinished scanner over 12 minutes behind shows **Updates delayed**. **Trial complete** requires both final flags. **Final update pending** means at least one final flag is missing after the deadline.

## Install the app

1. On Android, open [Four Finger](https://oomutooro.github.io/FourFinger-Portable/) in Chrome. Use **Install** if offered or go to **⋮ → Add to Home screen → Install**. If only a shortcut is offered, it opens the same monitor.
2. On iPhone, open the same page in Safari and use **Share → Add to Home Screen**. On desktop, use the website or the browser's install option.
3. Load it online at least once. After the service worker has cached the app and the browser has stored a summary, it can show saved figures offline. Check the warning and times. The app has no background trading process.
4. **Markets** includes Gold and displays a Gold breakdown by trade direction. The Gold EMA counts cover that filter's own observation period. **Crypto** selects one of five independent $10,000 simulated accounts. Compare timeframes using closed P&L. The curve follows cumulative net by completed exit. Equity also includes open positions. Win rates count profitable exits divided by all exits, including flat ones. Results exclude parallel research accounts.

## Fresh Windows x64 computer

For the latest mobile summaries use the link above. To inspect the full published dashboard and research files on a second PC, use Git for Windows in PowerShell from a new parent folder.

```powershell
git clone https://github.com/oomutooro/FourFinger-Portable.git
Set-Location FourFinger-Portable
.\runtime\python.exe -B checkpoint.py
.\Dashboard.cmd
```

The runtime is bundled. With no Git, download **Code → Download ZIP** from [main](https://github.com/oomutooro/FourFinger-Portable), extract the entire archive and open **Dashboard.cmd**. Use **RefreshHome.cmd** in a clean Git clone after a new full checkpoint. The full checkpoint on main is a snapshot. Only the smaller monitor summary updates automatically.

**Keep the second PC in viewing mode.** Install.cmd and Start.cmd launch a separate worker. To move the active worker, follow the [handover steps](README.md#move-the-worker-to-the-other-computer) before the deadline. An expired copy keeps its original history and cannot launch a fresh trial. A new experiment needs its own dates and separate ledgers.

## Office operations

The scheduled tasks are **FourFingerPaperWeek** for paper trading and **FourFingerPaperSummary** for public totals. Run the commands below in PowerShell in the project root on the office machine.

| Action | Command |
| --- | --- |
| Check the scanner snapshots | `.\Check.cmd` |
| View publisher status and next run | `.\PhoneMonitor.ps1 Status` |
| View latest publisher result | `Get-Content .\phone-monitor.log` |
| Disable only future summary uploads | `.\PhoneMonitor.ps1 Stop` |
| Reinstall public updates during this active trial | `.\PhoneMonitor.ps1 Install` |

A last task result of 0 indicates success after a run. The publisher retries temporary failures. If failures continue, check the network and GitHub sign-in on the office PC, then check the next scheduled run. The phone can still display the previous summary. Local logs and credentials are excluded from commits.

**Public data boundary.** GitHub Pages serves only `main/docs`. The separate [monitor-data branch](https://github.com/oomutooro/FourFinger-Portable/tree/monitor-data) holds one small public JSON file and its revision history. It includes totals, rounded cumulative P&L by exit, position counts, scanner health and Gold statistics. It excludes raw trades, news, files, chats, keys and account credentials. Disabling updates leaves previously published history available. The full public snapshots on main include simulated positions and trade logs. To deploy a change to the offline interface, increment the cache version in `docs/sw.js` and publish main.

## Monday, 4 January 2027 review

1. On the **office computer**, run Check.cmd and `.\runtime\python.exe -B checkpoint.py`. Check both final timestamps, closing positions and any scanner interruptions. Preserve the final ledger before making changes. Do not pull an older home copy over it.
2. Open Dashboard.cmd → Scorecard. Compare net after costs, average win and loss, trade counts, win rates and drawdown. Separate trades before and after the entry and sizing changes. Compare Gold longs and shorts and the five independent crypto timeframes.
3. Review blocked signals against the parallel studies separately. Check sample counts and matched windows before treating a difference as an improvement. Identify a single change to test in the next paper run.
4. If the final ledger is suitable for the public repo, run PublishCheckpoint.cmd once to publish the final detailed snapshot. The phone task only publishes aggregate results.

Browser references include [Chrome web apps](https://support.google.com/chrome/answer/9658361?hl=en&co=GENIE.Platform%3DAndroid) and [MDN installability](https://developer.mozilla.org/en-US/docs/Web/Progressive_web_apps/Guides/Making_PWAs_installable).
