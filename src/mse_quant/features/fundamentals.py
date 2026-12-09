from __future__ import annotations

import pandas as pd


def asof_fundamentals(dates: pd.DatetimeIndex, tickers: list[str], fund: pd.DataFrame, col: str) -> pd.DataFrame:
    """Point-in-time wide frame: value of `col` from the latest report_date <= each date.
    report_date MUST be the public availability date, not the fiscal period end."""
    out = pd.DataFrame(index=dates, columns=tickers, dtype=float)
    if fund.empty:
        return out
    for t in tickers:
        f = fund[fund.ticker == t].sort_values("report_date")[["report_date", col]].dropna()
        if f.empty:
            continue
        m = pd.merge_asof(pd.DataFrame({"d": dates}), f.rename(columns={"report_date": "d"}), on="d", direction="backward")
        out[t] = m[col].values
    return out

def earnings_yield(eps: pd.DataFrame, price: pd.DataFrame) -> pd.DataFrame:
    return eps / price

def div_yield_rel_median(dy: pd.DataFrame, window: int = 756) -> pd.DataFrame:
    return dy - dy.rolling(window, min_periods=252).median()
