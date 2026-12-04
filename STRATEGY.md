# STRATEGY.md — BTC Ledger bot

## What the bot does

The bot trades ETH, SOL and RAY against BTC on 15-minute candles, starting
from 1.0 BTC of paper money. It is a selective trend-follower with strict
drawdown control. The score is final BTC × (1 − worst drawdown), so the bot
is built to avoid churn and to protect the equity peak as much as to grow it.

## Signals (per asset, from closes only)

- **Trend:** EMA(12) vs EMA(24) of the asset's close price in pBTC.
- **Momentum:** 3-hour return (close vs 12 candles ago) and 6-hour return
  (close vs 24 candles ago). Volume is always "0" in this feed and is
  ignored; high/low are information only and are not used for decisions.
- **Warm-up:** no trading in an asset until 25 closes have been seen
  (~6 hours), so the EMAs and momentum windows are meaningful.

## Entry

Buy **40% of total holdings** when all of these hold:

1. EMA(12) is above EMA(24) — the short trend is up.
2. 3-hour momentum is at least **+1.0%** — the move is real, not noise.
3. 6-hour momentum is non-negative — the wider trend agrees.
4. Total position value is below **70% of total holdings** — exposure cap.
5. The asset is not in its post-sell cooldown, and more than 6 steps of
   the window remain.

## Exit

Sell the **whole position** (pct 100) when either fires:

1. **Trailing stop:** the close falls **4%** below the highest close since
   entry — caps the loss on any single position and locks in gains.
2. **Trend reversal:** EMA(12) drops below EMA(24) while 3-hour momentum
   is negative.

After a sell, the asset is on cooldown for **4 steps** (1 hour) before it
can be bought again, so a whipsaw cannot trigger repeated 0.3% fees.

## Fee awareness

Every trade costs 0.3% each way (0.6% round trip), so the bot trades
rarely and only on confirmed moves. On the practice window this produces
9 filled trades over 288 steps. The high entry bar (+1.0% in 3h) and the
wide 4% trailing stop were chosen by sweeping neighbouring values on the
practice window: the whole region (EMA 12/18–24, trail 4–5%, entry
0.8–1.5%) scores within 0.002 of the chosen values, so the parameters sit
on a broad plateau rather than a knife-edge fit.

## Ledger

The bot mirrors the engine's ledger in integer pBTC: BTC balance,
positions per asset, and pending orders that fill at the next candle's
open with the 0.3% fee. It sizes buys from its own estimate of total
holdings and never spends more than the balance less pending buys, so
orders are not rejected for insufficient funds.

## Determinism

No randomness, no wall-clock, no network. Decisions are a pure function
of the candle lines seen so far, so two runs on the same candles give
byte-identical answers.
