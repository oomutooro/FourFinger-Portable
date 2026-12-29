# Overnight paper trading review

**28 December 2026, 16:38 to 29 December 2026, 08:53 · Kampala time**

Across the primary accounts, 79 trades closed and 18 made money. The original records totalled **−$20.73**. Including $4.00 of missing crypto short entry fees brings the total to **−$24.73**. This sums closed trades across separate paper accounts. It excludes unrealized changes on open positions.

## Main accounts

| Account or subset | Closed | Wins | Net after costs |
|---|---:|---:|---:|
| Markets | 36 | 17 | +$0.55 |
| Gold within Markets | 9 | 5 | +$0.18 |
| Crypto | 43 | 1 | −$25.28 |
| Crypto trend within Crypto | 39 | 0 | −$21.67 |

Two Markets positions, gold and EUR/USD, were already open at the start and closed during the review. The other 34 Markets trades earned $0.93. Gold longs earned $0.22 across four exits. Five gold shorts won three times and lost $0.04 in total. M1 had no exits during this window.

Crypto lost $12.36 before transaction costs, $8.61 to fees and $4.31 to simulated slippage. Across all 40 short exits the old calculation had charged only the closing fee. Both legs now count. The corrected calculation uses the recorded quantities and fill prices, with no changes to past order sizes, stops, signals or fills. The original exit P&L is retained in the export. Figures round independently.

All 39 closed crypto trend positions lost money. They opened at 21 distinct scan times. Four trend positions opened together twice, at 18:45 on 28 December and 01:00 on 29 December.

I checked whether taking only one crypto trend position per scan would have improved the average. I grouped all 43 trend entries, including four still open at the cutoff, by entry second and kept the first symbol alphabetically, breaking ties by timeframe. The 20 selected positions that closed lost $11.44, averaging a $0.572 loss versus $0.556 for all 39 exits. The smaller total loss came from fewer trades. This check uses recorded entries and cannot account for new opportunities that freed capital might have allowed. The paper rules remain unchanged by this comparison.

## Direction and rejected entries

During the interval, including positions still open at the cutoff, main crypto opened 41 shorts and 14 longs. Markets opened 16 shorts and 22 longs. A sell can also close a long. Order counts cannot establish broad market direction.

| Crypto | Signals | Entered | Cost | BTC direction | Occupied | Cap | Earlier freeze |
|---|---:|---:|---:|---:|---:|---:|---:|
| M1 | 978 | 0 | 707 | 221 | 0 | 0 | 50 |
| M5 | 178 | 8 | 121 | 48 | 1 | 0 | 0 |
| M15 | 50 | 30 | 4 | 9 | 3 | 4 | 0 |
| M30 | 21 | 11 | 0 | 8 | 0 | 2 | 0 |
| H1 | 12 | 6 | 0 | 2 | 3 | 1 | 0 |

M1 was enabled later and remains enabled. Only the first failed check counts. The Markets event buffer cannot reconstruct all overnight blocks.

Across the five closed main-account gold shorts, copying each order at full size would have changed the combined −$0.041 to −$0.204 for five copies or −$0.408 for ten. The largest single setup loss would have grown from $0.27 to $1.37 or $2.74. This arithmetic assumes identical fills and proportional costs and ignores exposure limits. Splitting the same total quantity among tickets leaves modelled P&L unchanged.

## Six parallel studies

The table gives the **mean net return per closed $100 test**. The Markets column includes gold. The two reference studies only take longs. The four EMA studies test both sides. The primary accounts added short rules and new instruments during the window. Crypto news could block parallel entries while the primary account treated it as advisory. Different sample sizes and overlapping positions make this a diagnostic comparison.

| Study | Markets (n) | Crypto (n) | Gold (n) |
|---|---:|---:|---:|
| Original long signals | +0.078% (219) | — (0) | +0.051% (19) |
| Original longs with trail | +0.072% (220) | — (0) | +0.036% (20) |
| EMA 5/8 | −0.005% (227) | −0.645% (29) | −0.049% (25) |
| EMA 5/8 with trail | −0.003% (228) | −0.686% (28) | −0.063% (24) |
| EMA 20/50 | +0.079% (34) | −0.714% (6) | +0.096% (2) |
| Four EMA trend | −0.024% (223) | −0.633% (31) | −0.088% (19) |

There were 1,245 closed tests across all six studies. Both gold EMA 20/50 trades won, which leaves too little evidence to rank it above other rules. All nine gold shorts in the four EMA trend study lost, together costing $0.83. These simulations can overlap across rules and timeframes. Their returns should not be added to primary account results.

## Audit notes

- The interval uses exit times from 16:38 inclusive to 08:53 exclusive. Forward tests began at 16:38:10 for crypto and 16:38:18 for Markets. No missing trades were reconstructed. The Markets log recorded failed scans at 17:19 and 17:20 before the worker resumed. A series can also miss a candle due to a closed market, an unavailable quote or a late scan.
- The Markets totals use booked P&L, including the original conversion rates for closed FX trades. Crypto returns use committed cost as denominator. The original chart and prior risk checkpoints retain their contemporaneous values.
- [Trade ledger](trades.csv) contains the 79 primary exits and 1,245 parallel exits. [Breakdowns](results.csv) groups them by market, direction, strategy, timeframe and exit reason. Groups overlap, including the Gold subset.
- Rebuild from the project directory using `.\runtime\python.exe -B trial\session_review.py 2026-12-28T16:38 2026-12-29T08:53`. This reads the four JSON ledgers and writes the CSVs. It never starts the worker.
