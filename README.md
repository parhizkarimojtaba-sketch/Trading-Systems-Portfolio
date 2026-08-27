# EMA-Cross Trading Bot (Binance Testnet)

A clean, production-style sample bot showing how I build automated
trading systems: **strategy + risk management + safe architecture.**

> ⚠️ Educational sample on Binance **TESTNET** — no real funds involved.
> I build the system; markets decide the profits.

## Features

| Module | What it does |
|---|---|
| Strategy | EMA 9/21 crossover on closed candles (no repaint) |
| Stop-loss | ATR-based (2×ATR), checked every cycle |
| Position sizing | Fixed-fractional — every trade risks exactly 1% of equity |
| Kill-switch | Trading halts automatically at −3% daily drawdown |
| Logging | Full trade log to console + `bot.log` |
| Exchange layer | `ccxt` — same code works on Bybit, OKX, KuCoin, Gate… |

## Quick start

```bash
pip install ccxt pandas
# 1. Get free testnet keys: https://testnet.binance.vision
# 2. Paste them into bot.py (trading-only permissions)
python bot.py
```

## Security model

- Runs with **trading-only API keys** — never withdrawal access
- Testnet sandbox mode is hard-coded on in this sample
- All parameters (symbol, timeframe, risk %) in one config block

## What I build for clients

- TradingView-webhook executors (your alerts → live orders)
- Grid / DCA / breakout / signal-copier bots, spot & futures
- MT4/MT5 Expert Advisors (MQL4/MQL5)
- Backtesting with real costs: fees, slippage, funding

📩 Contact: [your LaborX profile link]
