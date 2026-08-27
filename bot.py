"""
EMA-Cross Trading Bot — Binance Testnet (Spot)
================================================
Portfolio sample by [YOUR NAME] — Trading Systems Developer

Strategy : EMA(fast) / EMA(slow) crossover with ATR-based stop-loss
Risk     : Fixed-fractional position sizing + daily loss kill-switch
Exchange : Binance Spot TESTNET via ccxt (safe — no real funds)

DISCLAIMER: Educational sample. I build the system; markets decide
the profits. Never run any bot with money you can't afford to lose.

Requirements:
    pip install ccxt pandas

Usage:
    1. Create free testnet API keys at https://testnet.binance.vision
    2. Fill API_KEY / API_SECRET below (trading-only permissions)
    3. python bot.py
"""

import time
import logging
from dataclasses import dataclass
from datetime import datetime, timezone

import ccxt
import pandas as pd

# ─────────────────────────── CONFIG ────────────────────────────────
API_KEY = "YOUR_TESTNET_API_KEY"
API_SECRET = "YOUR_TESTNET_API_SECRET"

SYMBOL = "BTC/USDT"
TIMEFRAME = "5m"
FAST_EMA = 9
SLOW_EMA = 21
ATR_PERIOD = 14
ATR_STOP_MULT = 2.0          # stop-loss distance = 2 x ATR

RISK_PER_TRADE = 0.01        # risk 1% of equity per trade
MAX_DAILY_LOSS = 0.03        # kill-switch: stop trading at -3% day
POLL_SECONDS = 30            # how often to check the market

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(message)s",
    handlers=[logging.FileHandler("bot.log"), logging.StreamHandler()],
)
log = logging.getLogger("ema-bot")


# ─────────────────────── RISK MANAGEMENT ───────────────────────────
@dataclass
class RiskManager:
    """Position sizing + daily kill-switch. The part most bots skip —
    and the reason most bots die."""
    risk_per_trade: float
    max_daily_loss: float
    day_start_equity: float = 0.0
    day: str = ""

    def refresh_day(self, equity: float) -> None:
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if today != self.day:
            self.day = today
            self.day_start_equity = equity
            log.info(f"New trading day. Baseline equity: {equity:.2f} USDT")

    def kill_switch_active(self, equity: float) -> bool:
        if self.day_start_equity <= 0:
            return False
        dd = (equity - self.day_start_equity) / self.day_start_equity
        if dd <= -self.max_daily_loss:
            log.warning(f"KILL-SWITCH: daily P&L {dd:.2%} <= -{self.max_daily_loss:.0%}. "
                        "No new trades until tomorrow (UTC).")
            return True
        return False

    def position_size(self, equity: float, entry: float, stop: float) -> float:
        """Fixed-fractional sizing: size so that (entry -> stop) loses
        exactly `risk_per_trade` of equity."""
        stop_distance = abs(entry - stop)
        if stop_distance <= 0:
            return 0.0
        risk_usdt = equity * self.risk_per_trade
        return round(risk_usdt / stop_distance, 6)


# ─────────────────────────── STRATEGY ──────────────────────────────
def fetch_candles(ex: ccxt.Exchange) -> pd.DataFrame:
    ohlcv = ex.fetch_ohlcv(SYMBOL, TIMEFRAME, limit=SLOW_EMA + ATR_PERIOD + 50)
    df = pd.DataFrame(ohlcv, columns=["ts", "open", "high", "low", "close", "vol"])
    df["ema_fast"] = df["close"].ewm(span=FAST_EMA, adjust=False).mean()
    df["ema_slow"] = df["close"].ewm(span=SLOW_EMA, adjust=False).mean()
    # True Range / ATR
    prev_close = df["close"].shift(1)
    tr = pd.concat([
        df["high"] - df["low"],
        (df["high"] - prev_close).abs(),
        (df["low"] - prev_close).abs(),
    ], axis=1).max(axis=1)
    df["atr"] = tr.rolling(ATR_PERIOD).mean()
    return df


def crossover_signal(df: pd.DataFrame) -> str | None:
    """Return 'buy' / 'sell' on a fresh EMA cross (last closed candle)."""
    a, b = df.iloc[-3], df.iloc[-2]          # use CLOSED candles only
    if a.ema_fast <= a.ema_slow and b.ema_fast > b.ema_slow:
        return "buy"
    if a.ema_fast >= a.ema_slow and b.ema_fast < b.ema_slow:
        return "sell"
    return None


# ──────────────────────────── ENGINE ───────────────────────────────
def get_equity(ex: ccxt.Exchange) -> float:
    bal = ex.fetch_balance()
    usdt = bal["total"].get("USDT", 0.0)
    base = bal["total"].get(SYMBOL.split("/")[0], 0.0)
    price = ex.fetch_ticker(SYMBOL)["last"]
    return usdt + base * price


def main() -> None:
    ex = ccxt.binance({
        "apiKey": API_KEY,
        "secret": API_SECRET,
        "enableRateLimit": True,
    })
    ex.set_sandbox_mode(True)                # ← TESTNET. Real funds never touched.
    log.info(f"Connected to Binance TESTNET | {SYMBOL} {TIMEFRAME} "
             f"| EMA {FAST_EMA}/{SLOW_EMA} | risk {RISK_PER_TRADE:.0%}/trade")

    rm = RiskManager(RISK_PER_TRADE, MAX_DAILY_LOSS)
    in_position = False
    stop_price = 0.0

    while True:
        try:
            equity = get_equity(ex)
            rm.refresh_day(equity)

            df = fetch_candles(ex)
            price = float(df.iloc[-1].close)
            atr = float(df.iloc[-2].atr)

            # ── manage open position: ATR stop-loss ──
            if in_position and price <= stop_price:
                base = ex.fetch_balance()["free"].get(SYMBOL.split("/")[0], 0)
                if base > 0:
                    ex.create_market_sell_order(SYMBOL, base)
                    log.info(f"STOP HIT @ {price:.2f} — position closed.")
                in_position = False

            # ── look for new entries ──
            signal = crossover_signal(df)
            if signal == "buy" and not in_position:
                if rm.kill_switch_active(equity):
                    time.sleep(POLL_SECONDS); continue
                stop_price = price - ATR_STOP_MULT * atr
                qty = rm.position_size(equity, price, stop_price)
                if qty > 0:
                    ex.create_market_buy_order(SYMBOL, qty)
                    in_position = True
                    log.info(f"BUY {qty} {SYMBOL} @ {price:.2f} | "
                             f"stop {stop_price:.2f} | equity {equity:.2f}")

            elif signal == "sell" and in_position:
                base = ex.fetch_balance()["free"].get(SYMBOL.split("/")[0], 0)
                if base > 0:
                    ex.create_market_sell_order(SYMBOL, base)
                    log.info(f"EXIT (cross down) @ {price:.2f}")
                in_position = False

        except ccxt.NetworkError as e:
            log.warning(f"Network issue, retrying: {e}")
        except Exception as e:
            log.error(f"Unexpected error: {e}")

        time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()
