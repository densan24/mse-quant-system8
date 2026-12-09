"""Chronological backtest. signal_fn(date) -> {ticker: weight} may use ONLY data up to `date`."""
from __future__ import annotations

import math

import numpy as np
import pandas as pd

from mse_quant.portfolio.transaction_costs import CostSchedule

from .execution import exec_price


def run_backtest(close: pd.DataFrame, volume: pd.DataFrame, signal_fn, costs: CostSchedule, capital: float,
                 rebalance_every: int = 20, slippage_bps: float = 50.0, max_adv_fraction: float = 0.20,
                 tbill_daily: pd.Series | None = None, dividends: pd.DataFrame | None = None, start_idx: int = 0) -> dict:
    dates = list(close.index)
    cash, hold = capital, {t: 0 for t in close.columns}
    last_px = {t: np.nan for t in close.columns}
    equity, turnover, cost_tot, rows = [], 0.0, 0.0, []
    pending = None
    for i, d in enumerate(dates):
        # 1. valuation inputs + dividends on ex-date (credited to holders at start of ex-date)
        if dividends is not None and d in dividends.index:
            for t, dv in dividends.loc[d].dropna().items():
                cash += hold.get(t, 0) * dv
        if tbill_daily is not None and d in tbill_daily.index and i > 0:
            cash *= 1 + float(tbill_daily.loc[d])
        for t in close.columns:
            if volume.loc[d, t] > 0 and close.loc[d, t] > 0:
                last_px[t] = close.loc[d, t]          # last genuine trade price used for marking
        # 2. execute orders decided on previous day (t+1 execution)
        if pending is not None:
            tgt, pdate = pending
            pending = None
            val = cash + sum(hold[t] * last_px[t] for t in hold if hold[t] and np.isfinite(last_px[t]))
            orders = []
            for t, w in tgt.items():
                px = close.loc[d, t]
                traded = volume.loc[d, t] > 0 and px > 0
                want = int(math.floor(w * val / px)) - hold[t] if traded else 0
                orders.append((t, want, px, traded))
            for t, want, px, traded in sorted(orders, key=lambda o: o[1]):      # sells first
                if want == 0 or not traded:
                    continue
                side = "BUY" if want > 0 else "SELL"
                tv = px * volume.loc[d, t]
                n = min(abs(want), int(max_adv_fraction * tv / px))
                ep = exec_price(side, px, slippage_bps)
                if side == "BUY":
                    while n > 0 and n * ep + costs.cost(n * ep) > cash:
                        n -= 1
                if n <= 0:
                    continue
                v = n * ep; c = costs.cost(v)
                cash += (v - c) if side == "SELL" else -(v + c)
                hold[t] += n if side == "BUY" else -n
                turnover += v; cost_tot += c
                rows.append((d, t, side, n, ep, c))
        # 3. mark to market, then decide (decision uses data through d only)
        eq = cash + sum(hold[t] * last_px[t] for t in hold if hold[t] and np.isfinite(last_px[t]))
        equity.append(eq)
        if i >= start_idx and (i - start_idx) % rebalance_every == 0 and i + 1 < len(dates):
            pending = (signal_fn(d), d)
    eq = pd.Series(equity, index=dates)
    return {"equity": eq, "returns": eq.pct_change().fillna(0), "turnover": turnover / capital,
            "total_costs": cost_tot, "trades": pd.DataFrame(rows, columns=["date", "ticker", "side", "shares", "price", "cost"])}
