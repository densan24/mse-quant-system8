"""Ledoit-Wolf covariance on genuine daily log returns, scaled to the alpha horizon (20 trading days)."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.covariance import LedoitWolf


@dataclass
class CovResult:
    cov: pd.DataFrame
    excluded: dict[str, str]
    notes: list[str]

def estimate_cov(genuine_ret: pd.DataFrame, window: int = 252, min_obs: int = 60, horizon: int = 20,
                 vol_floor_frac: float = 0.5) -> CovResult:
    """genuine_ret is NaN on stale/zero-trade days (never 0), so stale prices do not look like low risk.
    Tickers with < min_obs genuine observations are excluded (reported). Remaining NaNs are filled with the
    ticker's mean (zero after demeaning). Each daily vol is floored at vol_floor_frac * cross-sectional median."""
    w = genuine_ret.tail(window)
    lr = np.log1p(w)
    excluded, keep = {}, []
    for t in lr.columns:
        n = int(lr[t].notna().sum())
        if n < min_obs:
            excluded[t] = f"only {n} genuine returns (< {min_obs})"
        else:
            keep.append(t)
    notes: list[str] = []
    if len(keep) < 2:
        return CovResult(pd.DataFrame(index=keep, columns=keep, dtype=float), excluded, ["fewer than 2 eligible tickers"])
    x = lr[keep]
    x = x.fillna(x.mean())
    cov = LedoitWolf().fit(x.values).covariance_
    sd = np.sqrt(np.diag(cov))
    floor = vol_floor_frac * np.median(sd)
    adj = np.maximum(sd, floor)
    if (adj > sd).any():
        cov = cov * np.outer(adj / sd, adj / sd)
        notes.append("vol floor applied to " + ", ".join(np.array(keep)[adj > sd]))
    cov = (cov + cov.T) / 2 * horizon
    return CovResult(pd.DataFrame(cov, index=keep, columns=keep), excluded, notes)

def nearest_psd(c: np.ndarray, eps: float = 1e-10) -> np.ndarray:
    w, v = np.linalg.eigh((c + c.T) / 2)
    return (v * np.clip(w, eps, None)) @ v.T
