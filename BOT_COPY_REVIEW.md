# Review of trial/bot_copy.sol

I read the source without compiling, executing, deploying or funding it. This is a source review, not a security audit. No blockchain component is connected to Four Finger.

## What the file does

The owner supplies a complete trade plan, including two swaps, route, input amount, minimum outputs, minimum profit and deadline. The contract requests a flash loan, executes both swaps on a callback, checks its balance and approves repayment. It contains no market scanner, price comparison service or scheduler.

| Source lines | What applies to the paper bot |
| --- | --- |
| 127–137, 381–398 | Set a minimum after costs. Four Finger estimates break-even before an entry and requires a buffer. A paper trade can still lose. |
| 242–273, 319–335 | Check that the input still matches the intended operation. The worker checks the timeframe and current one-minute mark together. |
| 401–438 | Restrict instruments and reject expired plans. The existing symbol lists and short entry windows still apply. |
| 215–224 | Keep a pause independent of signal generation. M1 can collect quotes while new entries remain frozen. |

## Important differences

- The profit check uses the borrowed token balance after allowing for the original balance, principal and loan premium. It does not deduct the transaction sender's gas bill. See [Aave's flash loan guide](https://aave.com/docs/aave-v3/guides/flash-loans) and [Ethereum's gas documentation](https://ethereum.org/developers/docs/gas/).
- The pool is specified at deployment. The owner manages the router and token lists, and can move tokens while paused. The source alone cannot establish the identities, configuration or trustworthiness of any deployed instance.
- The first swap uses an amount reported by its router. The plan still depends on external contracts, token behavior and correct off-chain quotes. The contract cannot establish that a proposed route is worthwhile in advance.
- Four Finger simulates separate entries and exits over time. A volatility estimate is not a guaranteed minimum return. The paper worker has no wallet, router approval, borrowing or contract execution path.
