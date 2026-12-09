"""Point-in-time feature matrix. Panels are wide frames: index=trading date, columns=ticker.
Inputs: tr (total-return index), close, volume, turnover, bid/ask fields, genuine_ret (NaN on stale days),
masi (price index Series)."""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from . import fundamentals as F
from . import liquidity as L
from . import macro as M
from . import technical as T

H = 20

@dataclass
class Panels:
    tr: pd.DataFrame
    close: pd.DataFrame
    volume: pd.DataFrame
    genuine_ret: pd.DataFrame
    masi: pd.Series
    turnover: pd.DataFrame | None = None
    bid: pd.DataFrame | None = None
    ask: pd.DataFrame | None = None
    bid_vol: pd.DataFrame | None = None
    ask_vol: pd.DataFrame | None = None
    fundamentals: pd.DataFrame = field(default_factory=pd.DataFrame)
    macro: pd.DataFrame = field(default_factory=pd.DataFrame)

def winsorize_z(df: pd.DataFrame, lo=0.05, hi=0.95) -> pd.DataFrame:
    """Cross-sectional (per-date) winsorize + z-score. Uses only same-date information."""
    q_lo, q_hi = df.quantile(lo, axis=1), df.quantile(hi, axis=1)
    w = df.clip(lower=q_lo, upper=q_hi, axis=0)
    mu, sd = w.mean(axis=1), w.std(axis=1).replace(0, np.nan)
    return w.sub(mu, axis=0).div(sd, axis=0)

def raw_features(p: Panels) -> dict[str, pd.DataFrame]:
    tv = L.traded_value(p.turnover if p.turnover is not None else p.close * np.nan, p.close, p.volume)
    f = {
        "mom20": T.momentum(p.tr, 20), "mom60": T.momentum(p.tr, 60), "mom120": T.momentum(p.tr, 120),
        "vol20": T.volatility(p.genuine_ret, 20), "dist52w": T.dist_52w_high(p.tr),
        "drawdown": T.drawdown(p.tr), "trend50": T.trend(p.tr),
        "adv20_log": np.log1p(L.adv20(tv)), "zero_freq60": L.zero_trade_freq(p.volume, 60),
        "trade_freq20": L.trading_freq(p.volume, 20),
    }
    if p.bid_vol is not None and p.ask_vol is not None:
        f["ba_imbalance"] = L.bid_ask_imbalance(p.bid_vol, p.ask_vol)
    if p.bid is not None and p.ask is not None:
        f["spread"] = L.spread(p.bid, p.ask)
    if not p.fundamentals.empty:
        d, tk = p.close.index, list(p.close.columns)
        ey = F.earnings_yield(F.asof_fundamentals(d, tk, p.fundamentals, "eps"), p.close)
        dy = F.asof_fundamentals(d, tk, p.fundamentals, "dividend_yield")
        f["earn_yield"], f["div_yield"] = ey, dy
        f["div_yield_rel3y"] = F.div_yield_rel_median(dy)
        if not p.macro.empty:
            f["ey_minus_tbill364"] = M.ey_minus_tbill(ey, M.asof_series(d, p.macro, "tbill_364d"))
    return f

def forward_targets(tr: pd.DataFrame, masi: pd.Series, h: int = H) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Y = R_i(t..t+h) - R_masi(t..t+h) over TRADING-DATE rows; NaN until horizon elapsed."""
    ri = tr.shift(-h) / tr - 1
    rm = masi.reindex(tr.index).shift(-h) / masi.reindex(tr.index) - 1
    y_raw = ri.sub(rm, axis=0)
    # label also needs ticker traded at both ends; stale-end labels are kept (price still observable) but
    # NaN when the TR index itself is NaN
    return y_raw, winsorize_z(y_raw)

def build_features(p: Panels, h: int = H) -> pd.DataFrame:
    """Long frame indexed (date,ticker): z-scored features, *_avail flags, y_raw, y_z."""
    raw = raw_features(p)
    z = {k: winsorize_z(v) for k, v in raw.items()}
    y_raw, y_z = forward_targets(p.tr, p.masi, h)
    parts = {}
    for k, v in z.items():
        s = v.stack(future_stack=True)
        parts[k] = s.fillna(0.0)             # neutral imputation (documented)
        parts[k + "_avail"] = s.notna().astype(float)
    parts["y_raw"] = y_raw.stack(future_stack=True)
    parts["y_z"] = y_z.stack(future_stack=True)
    out = pd.DataFrame(parts)
    out.index.names = ["date", "ticker"]
    # only rows where the ticker had a quote that day belong to the date's universe
    present = p.close.notna().stack(future_stack=True)
    return out[present.reindex(out.index).fillna(False).astype(bool)]

def feature_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if not c.endswith("_avail") and c not in ("y_raw", "y_z")]
