# Main paper crypto exit audit

Trial through 2026-12-29 15:00:09 EAT. Closed trades only.
Gross strips fees and simulated slippage. Older short labels can disagree with the signal direction, so only explicit stops are classified separately.
End results do not establish what happened before an exit. Use new lifecycle observations to compare earlier marks.

| Strategy | Side | Exit | Trades | Gross wins | Net wins | Gross USD | Fees | Slippage | Net USD |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| bounce | Short | Stop | 1 | 0 | 0 | -0.922 | 0.201 | 0.100 | -1.224 |
| breakout | Long | Other | 8 | 1 | 0 | -2.310 | 1.596 | 0.798 | -4.703 |
| breakout | Long | Stop | 13 | 0 | 0 | -4.051 | 2.593 | 1.296 | -7.940 |
| breakout | Short | Other | 1 | 1 | 1 | 0.378 | 0.200 | 0.100 | 0.079 |
| breakout | Short | Stop | 3 | 0 | 0 | -2.388 | 0.602 | 0.301 | -3.291 |
| trend | Long | Other | 24 | 4 | 0 | -5.547 | 4.789 | 2.395 | -12.731 |
| trend | Long | Stop | 16 | 0 | 0 | -1.141 | 3.195 | 1.597 | -5.933 |
| trend | Short | Other | 40 | 1 | 0 | -10.906 | 8.011 | 4.006 | -22.923 |
