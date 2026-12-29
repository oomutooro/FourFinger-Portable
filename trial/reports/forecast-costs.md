# Forecast cost review

## Archived one-candle simulation

Each row groups the same matched windows differently. Do not add rows together.
Each call uses $100. A skipped call earns zero. Dollar totals overlap in time.
Entry uses the next open and exit uses that candle’s close. No intrabar stops.
Prices include an assumed 2 bp full spread, slippage of 1 bp per side for Markets
or 5 bp per side plus 10 bp fees per side for crypto. No financing or borrow fees.
Signals require a non-flat parent and a non-tied complete lower vote.
Agreement trades only when the two forecasts match. No portfolio filters.
Markets has no archived M1 here, so M5 results cover crypto only.

| Group | Windows | Lower gross | Lower net | Parent net | Agreement calls | Agreement net |
|---|---:|---:|---:|---:|---:|---:|
| AAPL | 156 | 0.149 | -6.090 | -6.172 | 143 | -5.611 |
| ADA | 1846 | 15.641 | -575.088 | -577.908 | 1768 | -551.539 |
| AMD | 174 | -0.073 | -7.031 | -5.715 | 157 | -5.693 |
| AMZN | 164 | -1.412 | -7.972 | -8.015 | 155 | -7.633 |
| AUDUSD | 173 | -0.990 | -7.910 | -7.683 | 162 | -7.357 |
| AVAX | 1916 | 6.247 | -606.909 | -610.041 | 1812 | -575.195 |
| AVGO | 179 | -0.250 | -7.410 | -8.817 | 161 | -7.395 |
| All | 24382 | 86.518 | -6297.280 | -6300.054 | 22584 | -5836.132 |
| BNB | 1846 | 24.159 | -566.552 | -568.729 | 1729 | -530.204 |
| BTC | 1989 | 10.658 | -625.842 | -617.386 | 1783 | -555.688 |
| Crypto | 19316 | 82.820 | -6098.335 | -6100.948 | 17921 | -5653.226 |
| DOGE | 1943 | 21.147 | -600.601 | -596.330 | 1815 | -557.497 |
| ETH | 2035 | 40.901 | -610.285 | -607.763 | 1812 | -537.665 |
| EURUSD | 171 | 0.063 | -6.777 | -6.822 | 161 | -6.400 |
| Forex | 1223 | -2.368 | -51.291 | -50.690 | 1129 | -47.231 |
| GBPUSD | 176 | -0.020 | -7.060 | -7.220 | 163 | -6.620 |
| GOOGL | 174 | -1.472 | -8.432 | -9.507 | 156 | -8.249 |
| H1 | 6352 | -4.278 | -1687.797 | -1687.982 | 6350 | -1687.810 |
| INTC | 167 | -2.117 | -8.796 | -6.237 | 159 | -7.197 |
| JNJ | 155 | -1.411 | -7.611 | -7.084 | 143 | -6.867 |
| JPM | 165 | -0.390 | -6.989 | -7.117 | 147 | -6.333 |
| KO | 161 | 2.848 | -3.592 | -5.120 | 153 | -4.037 |
| LINK | 1934 | 2.848 | -616.052 | -619.191 | 1784 | -569.626 |
| LTC | 1926 | -53.256 | -669.592 | -672.265 | 1806 | -632.532 |
| M15 | 8384 | 45.713 | -1961.524 | -1958.182 | 7102 | -1659.636 |
| M30 | 6442 | 34.429 | -1633.333 | -1636.476 | 6433 | -1634.266 |
| M5 | 3204 | 10.653 | -1014.624 | -1017.414 | 2699 | -854.421 |
| MCD | 155 | 1.475 | -4.725 | -5.898 | 144 | -4.871 |
| META | 150 | 1.162 | -4.838 | -5.768 | 133 | -4.623 |
| MSFT | 149 | -1.071 | -7.031 | -6.358 | 132 | -6.015 |
| Metals | 734 | 12.242 | -17.119 | -17.072 | 669 | -14.496 |
| NFLX | 159 | 0.869 | -5.492 | -5.675 | 151 | -5.263 |
| NVDA | 167 | 0.121 | -6.558 | -5.796 | 157 | -5.777 |
| NZDUSD | 176 | 0.060 | -6.980 | -6.664 | 161 | -6.222 |
| PFE | 147 | -4.450 | -10.331 | -9.266 | 142 | -9.598 |
| SOL | 1935 | 2.916 | -616.288 | -615.950 | 1799 | -572.593 |
| Stock CFDs | 3109 | -6.175 | -130.534 | -131.343 | 2865 | -121.180 |
| TSLA | 178 | -3.718 | -10.837 | -10.996 | 159 | -10.157 |
| USDCAD | 173 | -0.148 | -7.069 | -7.270 | 162 | -6.729 |
| USDCHF | 179 | -1.020 | -8.181 | -7.891 | 161 | -7.316 |
| USDJPY | 175 | -0.313 | -7.314 | -7.141 | 159 | -6.587 |
| V | 165 | 1.140 | -5.461 | -6.332 | 150 | -5.296 |
| WMT | 167 | 2.600 | -4.080 | -3.440 | 163 | -3.600 |
| XAGUSD | 182 | 2.537 | -4.743 | -4.929 | 171 | -4.396 |
| XAUUSD | 181 | 3.387 | -3.853 | -3.805 | 170 | -3.389 |
| XAUUSD H1 | 47 | 0.979 | -0.901 | -0.901 | 47 | -0.901 |
| XAUUSD M15 | 90 | 0.429 | -3.171 | -3.123 | 79 | -2.708 |
| XAUUSD M30 | 44 | 1.979 | 0.219 | 0.219 | 44 | 0.219 |
| XOM | 177 | -0.177 | -7.257 | -8.030 | 160 | -6.963 |
| XPDUSD | 187 | 3.877 | -3.604 | -3.728 | 170 | -2.986 |
| XPTUSD | 184 | 2.441 | -4.920 | -4.610 | 158 | -3.724 |
| XRP | 1946 | 11.560 | -611.125 | -615.385 | 1813 | -570.686 |

## Cooldown applied retrospectively to closed Four EMA trend trades

After a losing stop, exclude entries for three bar lengths on the same symbol,
frame and side. Keep all other recorded fills unchanged. No replacement trades.
This isolates one protection. It does not recreate the Guarded breakout strategy.

| Source | Local cutoff | Closed | Net USD | Skipped | Filtered USD | Difference |
|---|---|---:|---:|---:|---:|---:|
| markets | 2026-12-29 10:18:18 | 235 | -5.542 | 8 | -4.097 | +1.445 |
| crypto | 2026-12-29 10:18:08 | 32 | -20.228 | 1 | -19.612 | +0.617 |
