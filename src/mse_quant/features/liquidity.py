from __future__ import annotations

import numpy as np
import pandas as pd


def traded_value(turnover: pd.DataFrame, close: pd.DataFrame, volume: pd.DataFrame) -> pd.DataFrame:
    """Reported turnover where available, else close*volume. Units: MWK."""
    return turnover.where(turnover.notna(), close * volume)

def adv20(tv: pd.DataFrame) -> pd.DataFrame:
    return tv.fillna(0).rolling(20, min_periods=10).mean()

def zero_trade_freq(volume: pd.DataFrame, n: int = 60) -> pd.DataFrame:
    return (volume.fillna(0) <= 0).astype(float).rolling(n, min_periods=n // 2).mean()

def trading_freq(volume: pd.DataFrame, n: int = 20) -> pd.DataFrame:
    return 1 - zero_trade_freq(volume, n)

def bid_ask_imbalance(bid_vol: pd.DataFrame, ask_vol: pd.DataFrame) -> pd.DataFrame:
    tot = (bid_vol + ask_vol).replace(0, np.nan)
    return (bid_vol - ask_vol) / tot

def spread(bid: pd.DataFrame, ask: pd.DataFrame) -> pd.DataFrame:
    mid = (bid + ask) / 2
    s = (ask - bid) / mid
    return s.where((bid > 0) & (ask >= bid))  # unreliable quotes -> NaN, not zero
