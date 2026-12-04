#!/usr/bin/env python3
"""BTC Ledger bot — trend/momentum with trailing-stop drawdown control.

Reads one JSON candle line per asset on stdin, answers one JSON decision
line on stdout. Pure stdlib, fully deterministic (no randomness, no clock).

Strategy (see STRATEGY.md for the full description):
  * Per asset, track closes and EMA(12)/EMA(24) trend plus 3h/6h momentum.
  * Buy 40% of total holdings when fast EMA is above slow EMA, 3h momentum
    is clearly positive and 6h momentum is non-negative, with total
    exposure capped at 70% of holdings.
  * Sell the whole position on a trailing stop (4% below the peak since
    entry) or on trend reversal (fast EMA below slow EMA with negative
    3h momentum).
  * 4-step cooldown after a sell to avoid fee churn (0.3% per trade).
  * No new buys in the last 6 steps of the window.
  * The bot mirrors the engine's ledger (balances, positions, pending
    fills at next candle opens, 0.3% fee) so its sizing and position
    tracking stay accurate.
"""

import json
import sys

SCALE = 10 ** 12
START_PBTC = 1_000_000_000_000

ASSETS = ("ETH", "SOL", "RAY")

# --- strategy parameters (v2: tuned on the practice window, see below) ---
# Sweep findings (spec-based replay on the 288-step practice window):
# selective entries + wide stops beat churn: raising the entry momentum
# bar to +1.0% and widening the trailing stop to 4% cut trades from 25
# to 9 and lifted score 0.989 -> 1.051 BTC, drawdown 2.96% -> 1.91%.
# Neighbouring values (EMA 12/18-24, trail 4-5%, entry 0.8-1.5%) all
# land within 0.002 of the same score, so this is a broad plateau, not
# a knife-edge fit to the practice window.
EMA_FAST = 12
EMA_SLOW = 24
MOM_FAST_STEPS = 12      # 3h momentum window
MOM_SLOW_STEPS = 24      # 6h momentum window
WARMUP = 25              # closes needed before trading an asset
BUY_PCT = 40
MAX_EXPOSURE_PCT = 70    # cap on total position value / total holdings
TRAIL_STOP_PCT = 0.04    # sell if close falls 4% below peak since entry
ENTRY_MOM_FAST = 0.01    # need +1.0% over 3h to enter
COOLDOWN_STEPS = 4       # steps to wait after selling before rebuying
NO_BUY_LAST_STEPS = 6    # stop opening new positions near the end
TOTAL_STEPS = 288        # window length per the competition rules


def ema_alpha(span):
    return 2.0 / (span + 1.0)


class AssetState:
    def __init__(self):
        self.closes = []          # float closes in pBTC per unit
        self.ema_fast = None
        self.ema_slow = None
        self.qty = 0              # position, in 1e-12 units
        self.peak = 0.0           # highest close since entry
        self.cooldown = 0         # steps remaining before rebuy allowed
        self.pending = None       # pending order dict or None
        self.latest_close = 0     # int pBTC, latest close seen

    def update(self, close):
        self.closes.append(float(close))
        if self.ema_fast is None:
            self.ema_fast = float(close)
            self.ema_slow = float(close)
        else:
            af = ema_alpha(EMA_FAST)
            aslow = ema_alpha(EMA_SLOW)
            self.ema_fast += af * (float(close) - self.ema_fast)
            self.ema_slow += aslow * (float(close) - self.ema_slow)
        if self.qty > 0 and float(close) > self.peak:
            self.peak = float(close)

    def momentum(self, steps):
        if len(self.closes) <= steps:
            return None
        old = self.closes[-1 - steps]
        if old <= 0:
            return None
        return self.closes[-1] / old - 1.0


class Bot:
    def __init__(self):
        self.balance = START_PBTC
        self.assets = {a: AssetState() for a in ASSETS}
        self.step = -1            # current step index (distinct timestamps)
        self.last_t = None
        self.pending_spend = 0    # pBTC committed by pending buys

    # ---- ledger helpers (mirror of the engine rules) ----
    def total_holdings(self):
        total = self.balance
        for a in ASSETS:
            st = self.assets[a]
            if st.qty > 0 and st.latest_close > 0:
                total += (st.qty * st.latest_close) // SCALE
        return total

    def position_value_pct(self):
        e = self.total_holdings()
        if e <= 0:
            return 0.0
        pos = 0
        for a in ASSETS:
            st = self.assets[a]
            if st.qty > 0 and st.latest_close > 0:
                pos += (st.qty * st.latest_close) // SCALE
        return 100.0 * pos / e

    def apply_pending_fill(self, asset, open_price):
        """Apply this asset's pending order at this candle's open."""
        st = self.assets[asset]
        order = st.pending
        st.pending = None
        if order is None:
            return
        if order["action"] == "buy":
            spend = order["spend"]
            self.pending_spend -= spend
            qty = ((spend * 9970 // 10000) * SCALE) // open_price
            if qty <= 0:
                return  # rejected at fill, no BTC taken
            self.balance -= spend
            st.qty += qty
            st.peak = float(open_price)
        else:  # sell
            qty_sold = order["qty_sold"]
            if qty_sold <= 0 or st.qty <= 0:
                return
            qty_sold = min(qty_sold, st.qty)
            proceeds = ((qty_sold * open_price) // SCALE) * 9970 // 10000
            self.balance += proceeds
            st.qty -= qty_sold
            if st.qty == 0:
                st.peak = 0.0

    def drop_stale_pending(self):
        for a in ASSETS:
            st = self.assets[a]
            if st.pending is not None and st.pending["step"] < self.step - 1:
                if st.pending["action"] == "buy":
                    self.pending_spend -= st.pending["spend"]
                st.pending = None

    # ---- decision ----
    def decide(self, asset, line):
        st = self.assets[asset]
        open_price = int(line["open"])
        close = int(line["close"])

        # Step bookkeeping.
        t = line["t"]
        if t != self.last_t:
            self.last_t = t
            self.step += 1
        self.drop_stale_pending()

        # A pending order for this asset fills at this candle's open.
        if st.pending is not None and st.pending["step"] == self.step - 1:
            self.apply_pending_fill(asset, open_price)

        st.latest_close = close
        st.update(close)
        if st.cooldown > 0:
            st.cooldown -= 1

        try:
            return self._strategy(asset, st)
        except Exception:
            return {"action": "hold"}

    def _strategy(self, asset, st):
        close = float(st.latest_close)
        if len(st.closes) < WARMUP or close <= 0:
            return {"action": "hold"}

        mom_fast = st.momentum(MOM_FAST_STEPS)
        mom_slow = st.momentum(MOM_SLOW_STEPS)
        if mom_fast is None or mom_slow is None:
            return {"action": "hold"}

        steps_left = TOTAL_STEPS - self.step - 1

        if st.qty > 0:
            # --- exit logic ---
            if close < st.peak * (1.0 - TRAIL_STOP_PCT):
                return self._sell(asset, st, 100)
            if st.ema_fast < st.ema_slow and mom_fast < 0:
                return self._sell(asset, st, 100)
            return {"action": "hold"}

        # --- entry logic ---
        if st.cooldown > 0:
            return {"action": "hold"}
        if steps_left < NO_BUY_LAST_STEPS:
            return {"action": "hold"}
        if st.ema_fast <= st.ema_slow:
            return {"action": "hold"}
        if mom_fast < ENTRY_MOM_FAST or mom_slow < 0:
            return {"action": "hold"}
        if self.position_value_pct() >= MAX_EXPOSURE_PCT:
            return {"action": "hold"}
        return self._buy(asset, st, BUY_PCT)

    def _buy(self, asset, st, pct):
        e = self.total_holdings()
        if e <= 0:
            return {"action": "hold"}
        affordable = (self.balance - self.pending_spend) * 100 // e
        pct = min(pct, affordable)
        if pct < 20:
            return {"action": "hold"}
        spend = e * pct // 100
        if spend <= 0:
            return {"action": "hold"}
        st.pending = {"action": "buy", "spend": spend, "step": self.step}
        self.pending_spend += spend
        return {"action": "buy", "pct": pct}

    def _sell(self, asset, st, pct):
        e = self.total_holdings()
        if e <= 0 or st.qty <= 0:
            return {"action": "hold"}
        amount = (e * pct // 100) * SCALE // st.latest_close
        qty_sold = min(amount, st.qty) if amount > 0 else 0
        if qty_sold <= 0:
            return {"action": "hold"}
        st.pending = {
            "action": "sell",
            "qty_sold": qty_sold,
            "step": self.step,
        }
        st.cooldown = COOLDOWN_STEPS
        return {"action": "sell", "pct": pct}


def main():
    bot = Bot()
    out = sys.stdout
    for raw in sys.stdin:
        raw = raw.strip()
        if not raw:
            continue
        try:
            line = json.loads(raw)
            asset = line["asset"]
            if asset not in bot.assets:
                out.write('{"action":"hold"}\n')
                out.flush()
                continue
            decision = bot.decide(asset, line)
        except Exception:
            decision = {"action": "hold"}
        out.write(json.dumps(decision, separators=(",", ":")) + "\n")
        out.flush()


if __name__ == "__main__":
    main()
