from __future__ import annotations

import numpy as np
import pandas as pd


def xs_standardize(pred: pd.Series) -> pd.Series:
    """Standardize predictions within each date."""
    g = pred.groupby(level="date")
    return (pred - g.transform("mean")) / g.transform("std").replace(0, np.nan)

def blend(preds: dict[str, pd.Series], weights: dict[str, float] | None = None) -> pd.Series:
    names = list(preds)
    w = weights or {n: 1 / len(names) for n in names}
    assert abs(sum(w.values()) - 1) < 1e-9, "weights must sum to 1"
    return sum(w[n] * xs_standardize(preds[n]).fillna(0) for n in names)

def rolling_ic_weights(ic_hist: dict[str, pd.Series], min_obs: int = 60, window: int = 120,
                       fallback: dict[str, float] | None = None) -> dict[str, float]:
    """Performance weights from trailing IC (clipped at 0). Falls back to equal weights unless
    every model has >= min_obs IC observations AND at least one has positive mean IC."""
    names = list(ic_hist)
    fb = fallback or {n: 1 / len(names) for n in names}
    means = {}
    for n in names:
        s = ic_hist[n].dropna().tail(window)
        if len(s) < min_obs:
            return fb
        means[n] = max(s.mean(), 0.0)
    tot = sum(means.values())
    return fb if tot <= 0 else {n: m / tot for n, m in means.items()}
