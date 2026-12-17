"""Walk-forward evaluation with purge, metrics, regimes. Purely chronological; no random CV."""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.stats import spearmanr


def daily_ic(pred: pd.Series, y: pd.Series, min_names: int = 4) -> pd.Series:
    df = pd.concat({"p": pred, "y": y}, axis=1).dropna()
    out = {}
    for d, g in df.groupby(level="date"):
        if len(g) >= min_names and g.p.nunique() > 1 and g.y.nunique() > 1:
            out[d] = spearmanr(g.p, g.y).statistic
    return pd.Series(out, dtype=float)

def quartile_spread(pred: pd.Series, y_raw: pd.Series, min_names: int = 8) -> pd.Series:
    df = pd.concat({"p": pred, "y": y_raw}, axis=1).dropna()
    out = {}
    for d, g in df.groupby(level="date"):
        if len(g) < min_names:
            continue
        k = max(1, len(g) // 4)
        g = g.sort_values("p")
        out[d] = g.y.iloc[-k:].mean() - g.y.iloc[:k].mean()
    return pd.Series(out, dtype=float)

def train_test_splits(dates: list, train_window: int = 756, purge: int = 20, interval: int = 20, h: int = 20):
    """Yield (train_dates, test_dates). A train date t is usable only if its label (t+h) is realised
    strictly before the first test date: t <= s - 1 - max(purge, h)."""
    gap = max(purge, h)
    s = train_window
    while s < len(dates):
        end = s - 1 - gap
        start = max(0, end - train_window + 1)
        if end - start + 1 > 0:
            yield dates[start:end + 1], dates[s:min(s + interval, len(dates))]
        s += interval

def walk_forward(df: pd.DataFrame, feats: list[str], fit_fn, train_window=756, purge=20, interval=20, h=20,
                 calendar_dates: list | None = None) -> pd.Series:
    """fit_fn(train_df) -> object with .predict(X). Returns out-of-sample predictions.

    calendar_dates may include sessions with no eligible rows, so purge gaps are
    measured against the market calendar rather than the filtered feature panel.
    """
    dates = sorted(calendar_dates if calendar_dates is not None else df.index.get_level_values("date").unique())
    preds = []
    for tr_d, te_d in train_test_splits(dates, train_window, purge, interval, h):
        tr = df[df.index.get_level_values("date").isin(tr_d)].dropna(subset=["y_z"])
        te = df[df.index.get_level_values("date").isin(te_d)]
        if len(tr) < 50 or te.empty:
            continue
        m = fit_fn(tr)
        preds.append(pd.Series(m.predict(te[feats].values), index=te.index))
    return pd.concat(preds) if preds else pd.Series(dtype=float)

def tune_ridge_nested(train: pd.DataFrame, feats: list[str], alphas, h=20, val_days=120) -> float:
    """Inner walk-forward: validate on the last val_days of the training window, fitting only on
    dates whose labels are realised before validation starts."""
    from .ridge_model import fit_ridge
    dates = sorted(train.index.get_level_values("date").unique())
    if len(dates) < val_days + 2 * h + 30:
        return 10.0
    v0 = len(dates) - val_days
    inner = train[train.index.get_level_values("date").isin(dates[: v0 - h - 1])].dropna(subset=["y_z"])
    val = train[train.index.get_level_values("date").isin(dates[v0:])]
    best, best_ic = 10.0, -np.inf
    for a in alphas:
        m = fit_ridge(inner[feats].values, inner["y_z"].values, a)
        ic = daily_ic(pd.Series(m.predict(val[feats].values), index=val.index), val["y_z"]).mean()
        if np.isfinite(ic) and ic > best_ic:
            best, best_ic = a, ic
    return best

def evaluate(pred: pd.Series, df: pd.DataFrame, masi: pd.Series, regime_window: int = 60) -> dict:
    y_z, y_raw = df.loc[pred.index, "y_z"], df.loc[pred.index, "y_raw"]
    ic = daily_ic(pred, y_z)
    spread = quartile_spread(pred, y_raw)
    trailing = masi / masi.shift(regime_window) - 1           # known at t -> regime label has no look-ahead
    reg = trailing.reindex(ic.index).map(lambda v: "bull" if v > 0 else ("bear" if v <= 0 else None))
    by_reg = {r: {"mean_ic": float(ic[reg == r].mean()), "n": int((reg == r).sum())} for r in ("bull", "bear")}
    wide = pred.unstack("ticker")
    stab = wide.corrwith(wide.shift(1), axis=1, method="spearman").mean() if len(wide) > 1 else np.nan
    k = lambda r: set(r.nlargest(max(1, r.notna().sum() // 4)).index)
    tops = [k(r) for _, r in wide.iterrows()]
    turn = np.mean([1 - len(a & b) / max(len(a), 1) for a, b in zip(tops[:-1], tops[1:])]) if len(tops) > 1 else np.nan
    out = {"n_dates": int(ic.count()), "ic_mean": float(ic.mean()), "ic_std": float(ic.std()),
           "ic_ir": float(ic.mean() / ic.std()) if ic.std() else np.nan,
           "spread_mean": float(spread.mean()) if len(spread) else np.nan,
           "rank_stability": float(stab), "top_quartile_turnover": float(turn), "by_regime": by_reg}
    out["gates"] = {"ic_positive": out["ic_mean"] > 0, "ic_above_0.05": out["ic_mean"] > 0.05,
                    "spread_positive": bool(out["spread_mean"] > 0),
                    "both_regimes_positive_ic": all(v["mean_ic"] > 0 for v in by_reg.values() if v["n"] > 0)}
    return out
