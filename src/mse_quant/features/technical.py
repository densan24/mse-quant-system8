"""Price-dynamics features. All use only data up to and including date t (rolling/trailing)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def momentum(tr: pd.DataFrame, n: int) -> pd.DataFrame:
    return tr / tr.shift(n) - 1

def volatility(genuine_ret: pd.DataFrame, n: int = 20) -> pd.DataFrame:
    return genuine_ret.rolling(n, min_periods=max(5, n // 2)).std()

def dist_52w_high(tr: pd.DataFrame, n: int = 252) -> pd.DataFrame:
    return tr / tr.rolling(n, min_periods=60).max() - 1

def drawdown(tr: pd.DataFrame) -> pd.DataFrame:
    return tr / tr.cummax() - 1

def trend(tr: pd.DataFrame, n: int = 50) -> pd.DataFrame:
    return tr / tr.rolling(n, min_periods=n // 2).mean() - 1

def log_returns_genuine(genuine_ret: pd.DataFrame) -> pd.DataFrame:
    return np.log1p(genuine_ret)
