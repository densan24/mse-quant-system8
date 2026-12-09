"""Adjusted and total-return series.

Convention: adjustment_factor f multiplies ALL prices strictly before ex_date
(2-for-1 split: f=0.5; 1-for-4 bonus: f=1/1.25=0.8). Cash dividends are handled via total return:
r_t = (P_t + D_t) / P_{t-1} - 1 on a split-adjusted basis.
"""
from __future__ import annotations

import pandas as pd


def adjust_ticker(quotes: pd.DataFrame, actions: pd.DataFrame) -> pd.DataFrame:
    """quotes: trade_date, close (one ticker). actions: ex_date, action_type, adjustment_factor, cash_dividend."""
    q = quotes.sort_values("trade_date").reset_index(drop=True).copy()
    q["raw_close"] = q["close"]
    d = pd.to_datetime(q["trade_date"])
    cum = pd.Series(1.0, index=q.index)
    div = pd.Series(0.0, index=q.index)
    for _, a in actions.iterrows():
        ex = pd.Timestamp(a.ex_date)
        if a.action_type in ("SPLIT", "BONUS", "OTHER") and pd.notna(a.adjustment_factor):
            cum[d < ex] *= a.adjustment_factor
    for _, a in actions.iterrows():
        if a.action_type == "CASH_DIVIDEND" and pd.notna(a.cash_dividend):
            ex = pd.Timestamp(a.ex_date)
            later = pd.Series(1.0, index=q.index)
            for _, b in actions.iterrows():
                if b.action_type in ("SPLIT", "BONUS", "OTHER") and pd.notna(b.adjustment_factor) and pd.Timestamp(b.ex_date) > ex:
                    later *= b.adjustment_factor
            idx = q.index[d == ex]
            if len(idx):
                div[idx[0]] += a.cash_dividend * later.iloc[0]
    q["adj_close"] = q["raw_close"] * cum
    q["adj_dividend"] = div
    q["tr_return"] = (q["adj_close"] + q["adj_dividend"]) / q["adj_close"].shift(1) - 1
    q["tr_index"] = (1 + q["tr_return"].fillna(0)).cumprod()
    return q
