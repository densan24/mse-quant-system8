from __future__ import annotations

import numpy as np
import pandas as pd


def perf_metrics(ret: pd.Series, bench: pd.Series | None = None, rf: pd.Series | None = None, ppy: int = 252) -> dict:
    r = ret.dropna()
    if len(r) < 2:
        return {}
    eq = (1 + r).cumprod()
    yrs = len(r) / ppy
    cagr = eq.iloc[-1] ** (1 / yrs) - 1
    vol = r.std() * np.sqrt(ppy)
    rfa = (rf.reindex(r.index).fillna(0) if rf is not None else pd.Series(0.0, index=r.index))
    ex = r - rfa
    sharpe = ex.mean() / ex.std() * np.sqrt(ppy) if ex.std() > 0 else np.nan
    dd = eq / eq.cummax() - 1
    mdd = dd.min()
    out = {"total_return": float(eq.iloc[-1] - 1), "cagr": float(cagr), "vol": float(vol), "sharpe": float(sharpe),
           "max_drawdown": float(mdd), "calmar": float(cagr / abs(mdd)) if mdd < 0 else np.nan}
    if bench is not None:
        b = bench.reindex(r.index).fillna(0)
        a = r - b
        te = a.std() * np.sqrt(ppy)
        out.update({"excess_cagr": float(cagr - ((1 + b).prod() ** (1 / yrs) - 1)), "tracking_error": float(te),
                    "info_ratio": float(a.mean() * ppy / te) if te > 0 else np.nan,
                    "win_rate_vs_bench": float((a > 0).mean())})
    return out
