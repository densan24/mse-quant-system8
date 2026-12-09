from __future__ import annotations

import pandas as pd


def asof_series(dates: pd.DatetimeIndex, macro: pd.DataFrame, col: str) -> pd.Series:
    """Latest macro observation dated <= each date (no look-ahead). Yields in percent."""
    m = macro[["date", col]].dropna().sort_values("date")
    m["date"] = pd.to_datetime(m["date"])
    r = pd.merge_asof(pd.DataFrame({"date": dates}), m, on="date", direction="backward")
    return pd.Series(r[col].values, index=dates)

def ey_minus_tbill(ey: pd.DataFrame, tbill_pct: pd.Series) -> pd.DataFrame:
    return ey.sub(tbill_pct / 100.0, axis=0)
