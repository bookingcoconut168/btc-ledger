# BTC Ledger bot

[![make.fun · BTC Ledger](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=btc-ledger)
[![rank](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/bookingcoconut168/btc-ledger/rank.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=btc-ledger)
[![reward](https://make.fun/badge/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4/bookingcoconut168/btc-ledger/reward.svg)](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4?utm_source=github&utm_medium=readme&utm_campaign=btc-ledger)

A paper-trading bot for the [BTC Ledger: Trade 14 Assets, Keep the Most BTC](https://make.fun/bounty/u-elha-btc-ledger-trade-14-assets-keep-the-most-2f05f6c4) bounty ($50, deadline 2026-12-11 12:00 UTC). It starts with 1 BTC of paper money and trades ETH, SOL and RAY against BTC on 15-minute candles.

**Strategy:** selective trend-following with strict drawdown control — EMA(12)/EMA(24) trend plus 3h/6h momentum for entries (buy 40% of holdings, exposure capped at 70%), a 4% trailing stop or trend reversal for exits, and a 4-step cooldown after each sell. Practice window (2026-12-01–2026-12-04, 288 steps): score **1.0506 BTC**, worst drawdown **1.91%**, 9 filled trades, deterministic.

Referral code: `2qj54jr9`

## Run it

```sh
python3.13 main.py   # reads JSON candle lines on stdin, answers one JSON decision per line
```

## Files

- `main.py` — entrypoint (Python 3.13, stdlib only): the trading bot
- `STRATEGY.md` — full strategy description (required by the bounty)
- `LICENSE` — MIT
- `.makefun/owner.json` — payout wallet claim
