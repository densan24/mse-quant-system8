"""Stale-price handling: preserve raw observations, add marked valuation series."""
from __future__ import annotations

import numpy as np
import pandas as pd


def add_valuation_series(df: pd.DataFrame) -> pd.DataFrame:
    """df: one ticker sorted by trade_date with close, volume. Adds:
    traded (volume>0), valuation_price (ffilled, for marking only), is_stale,
    genuine_return (only when today AND the prior observation are real trades)."""
    d = df.sort_values("trade_date").copy()
    d["traded"] = d["volume"].fillna(0) > 0
    d["is_stale"] = ~d["traded"]
    d["valuation_price"] = d["close"].where(d["traded"]).ffill()
    prev_traded = d["traded"].shift(1, fill_value=False)
    ret = d["close"] / d["close"].shift(1) - 1
    d["genuine_return"] = ret.where(d["traded"] & prev_traded, np.nan)
    return d
