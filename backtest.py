"""
Backtest Report Generator — EMA Cross Strategy
===============================================
Portfolio sample by [YOUR NAME] — Trading Systems Developer

Generates a professional backtest report (equity curve, drawdown,
stats table) from synthetic-but-realistic BTC price data. With real
client work, this connects to exchange OHLCV data via ccxt.

Includes what most "backtests" conveniently forget:
  - trading fees (0.1% per side)
  - slippage (0.05%)

Usage:  python backtest.py   ->  backtest_report.png + stats printed
"""

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

# ── Config ─────────────────────────────────────────────────────────
FAST, SLOW = 21, 55
FEE = 0.001          # 0.1% taker fee per side
SLIPPAGE = 0.0005    # 0.05% slippage per fill
START_EQUITY = 10_000
SEED = 55

# ── 1. Price data (synthetic GBM with trend regimes; replace with
#      ccxt.fetch_ohlcv for real work) ─────────────────────────────
rng = np.random.default_rng(SEED)
n = 2000                                    # ~2000 4h candles (~11 months)
# trending regimes (bull / bear / chop) — EMA-cross needs trends to work
regime = np.repeat(rng.choice([0.0018, -0.0012, 0.0002], 20,
                              p=[0.45, 0.25, 0.30]), n // 20)
rets = rng.normal(regime[:n], 0.010)
price = 30_000 * np.exp(np.cumsum(rets))
idx = pd.date_range("2025-01-01", periods=n, freq="4h")
df = pd.DataFrame({"close": price}, index=idx)

# ── 2. Strategy: EMA cross, long/flat ─────────────────────────────
df["ema_f"] = df["close"].ewm(span=FAST, adjust=False).mean()
df["ema_s"] = df["close"].ewm(span=SLOW, adjust=False).mean()
df["pos"] = np.where(df["ema_f"] > df["ema_s"], 1.0, 0.0)
df["pos"] = df["pos"].shift(1).fillna(0)            # act on NEXT bar (no lookahead)

df["ret"] = df["close"].pct_change().fillna(0)
trades = df["pos"].diff().abs().fillna(0)           # 1 on each entry/exit
df["strat_ret"] = df["pos"] * df["ret"] - trades * (FEE + SLIPPAGE)

df["equity"] = START_EQUITY * (1 + df["strat_ret"]).cumprod()
df["bh_equity"] = START_EQUITY * (1 + df["ret"]).cumprod()

# ── 3. Stats ───────────────────────────────────────────────────────
eq = df["equity"]
roll_max = eq.cummax()
dd = eq / roll_max - 1
years = (df.index[-1] - df.index[0]).days / 365.25
cagr = (eq.iloc[-1] / START_EQUITY) ** (1 / years) - 1
ann = np.sqrt(6 * 365)                              # 4h bars -> annualization
sharpe = df["strat_ret"].mean() / (df["strat_ret"].std() + 1e-12) * ann
n_trades = int(trades.sum() // 2)

# per-trade P&L for win rate
pos_change = df["pos"].diff().fillna(df["pos"])
entries = df.index[pos_change == 1]
exits = df.index[pos_change == -1]
pnl = []
for e, x in zip(entries, exits):
    pnl.append(df.loc[e:x, "strat_ret"].sum())
pnl = pd.Series(pnl)
win_rate = (pnl > 0).mean() if len(pnl) else 0
pf = pnl[pnl > 0].sum() / abs(pnl[pnl < 0].sum()) if (pnl < 0).any() else np.inf

stats = {
    "Period": f"{df.index[0]:%Y-%m-%d} → {df.index[-1]:%Y-%m-%d}",
    "Bars (4h)": n,
    "Final Equity": f"${eq.iloc[-1]:,.0f}",
    "Net Return": f"{eq.iloc[-1] / START_EQUITY - 1:+.1%}",
    "CAGR": f"{cagr:+.1%}",
    "Max Drawdown": f"{dd.min():.1%}",
    "Sharpe (ann.)": f"{sharpe:.2f}",
    "Trades": n_trades,
    "Win Rate": f"{win_rate:.0%}",
    "Profit Factor": f"{pf:.2f}",
    "Costs modeled": f"fee {FEE:.1%}/side + slip {SLIPPAGE:.2%}",
}

# ── 4. Report figure ───────────────────────────────────────────────
plt.style.use("dark_background")
fig = plt.figure(figsize=(12, 8.5), facecolor="#0d1117")
gs = fig.add_gridspec(3, 2, height_ratios=[2.2, 1, 1.1], hspace=0.45, wspace=0.25)

ax1 = fig.add_subplot(gs[0, :])
ax1.plot(eq.index, eq, color="#2f81f7", lw=1.6, label="Strategy")
ax1.plot(df.index, df["bh_equity"], color="#8b949e", lw=1.0, alpha=0.7, label="Buy & Hold")
ax1.set_title("EMA 21/55 Cross — Equity Curve (fees + slippage included)",
              fontsize=13, color="#e6edf3", pad=10)
ax1.legend(frameon=False); ax1.grid(alpha=0.15)
ax1.set_facecolor("#0d1117")

ax2 = fig.add_subplot(gs[1, :])
ax2.fill_between(dd.index, dd * 100, 0, color="#f85149", alpha=0.55)
ax2.set_title("Drawdown (%)", fontsize=11, color="#e6edf3")
ax2.grid(alpha=0.15); ax2.set_facecolor("#0d1117")

ax3 = fig.add_subplot(gs[2, 0])
ax3.hist(pnl * 100, bins=25, color="#3fb950", edgecolor="#0d1117")
ax3.set_title("Per-Trade Return Distribution (%)", fontsize=11, color="#e6edf3")
ax3.grid(alpha=0.15); ax3.set_facecolor("#0d1117")

ax4 = fig.add_subplot(gs[2, 1]); ax4.axis("off")
rows = [[k, str(v)] for k, v in stats.items()]
tbl = ax4.table(cellText=rows, loc="center", cellLoc="left", colWidths=[0.45, 0.55])
tbl.auto_set_font_size(False); tbl.set_fontsize(9); tbl.scale(1, 1.35)
for (r, c), cell in tbl.get_celld().items():
    cell.set_edgecolor("#30363d"); cell.set_facecolor("#161b22")
    cell.get_text().set_color("#e6edf3" if c else "#8b949e")

fig.text(0.5, 0.015, "Backtest sample by [YOUR NAME] — Trading Systems Developer · "
         "Past performance ≠ future results", ha="center", fontsize=8, color="#8b949e")

fig.savefig("backtest_report.png", dpi=150, bbox_inches="tight", facecolor="#0d1117")
print("Saved: backtest_report.png\n")
for k, v in stats.items():
    print(f"{k:>16}: {v}")
