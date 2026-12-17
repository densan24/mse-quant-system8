"""Reproducible, purged walk-forward evaluation for MSE model research.

The 252-session production gate is not enough for the primary 756-session
research window. This module therefore supports a clearly labelled diagnostic
short-window evaluation; it must never be confused with the primary validation.
"""
from __future__ import annotations

import pandas as pd

from mse_quant.features.pipeline import feature_columns
from mse_quant.models.ensemble import blend
from mse_quant.models.training import make_lgbm_fit, make_ridge_fit
from mse_quant.models.validation import evaluate, train_test_splits, walk_forward

DEFAULT_TRAIN_WINDOW = 60
DEFAULT_PURGE = 20
DEFAULT_INTERVAL = 20
DEFAULT_HORIZON = 20
MIN_FEATURE_HISTORY = 120


def evaluate_walk_forward(
    frame: pd.DataFrame,
    masi: pd.Series,
    *,
    train_window: int = DEFAULT_TRAIN_WINDOW,
    purge: int = DEFAULT_PURGE,
    interval: int = DEFAULT_INTERVAL,
    horizon: int = DEFAULT_HORIZON,
) -> dict:
    """Evaluate Ridge, LightGBM and their equal-weight blend out of sample.

    Only rows with a fully observed 120-session momentum lookback and a
    realised forward target are eligible. Each test fold is separated from
    its training data by at least max(purge, horizon) trading sessions.
    """
    if not isinstance(frame.index, pd.MultiIndex) or list(frame.index.names) != ["date", "ticker"]:
        raise ValueError("frame must have a (date, ticker) MultiIndex")
    if "mom120_avail" not in frame.columns:
        raise ValueError("mom120_avail is required to enforce the feature lookback")
    if train_window <= max(purge, horizon) or interval < 1 or horizon < 1:
        raise ValueError("invalid walk-forward window or horizon")

    eligible = frame.loc[
        frame["mom120_avail"].fillna(0).astype(float).gt(0)
    ].dropna(subset=["y_z", "y_raw"]).sort_index()
    eligible_dates = sorted(eligible.index.get_level_values("date").unique())
    calendar_dates = sorted(pd.Index(masi.index).unique())
    if not eligible_dates or not calendar_dates:
        raise ValueError("no labelled rows have the full 120-session feature history")

    split_start = MIN_FEATURE_HISTORY + train_window + max(purge, horizon)
    splits = list(train_test_splits(
        calendar_dates, train_window=split_start, purge=purge, interval=interval, h=horizon
    ))
    if not splits:
        raise ValueError(
            f"not enough eligible history for one fold: {len(eligible_dates)} eligible sessions, "
            f"{train_window} initial window and {max(purge, horizon)}-session purge"
        )

    features = feature_columns(eligible)
    ridge = walk_forward(
        eligible, features, make_ridge_fit(features),
        train_window=split_start, purge=purge, interval=interval, h=horizon,
        calendar_dates=calendar_dates,
    )
    lightgbm = walk_forward(
        eligible, features, make_lgbm_fit(features),
        train_window=split_start, purge=purge, interval=interval, h=horizon,
        calendar_dates=calendar_dates,
    )
    if ridge.empty or lightgbm.empty:
        raise ValueError("walk-forward evaluation produced no out-of-sample predictions")

    ensemble = blend({"ridge": ridge, "lightgbm": lightgbm})
    metrics = {
        "ridge": evaluate(ridge, eligible, masi),
        "lightgbm": evaluate(lightgbm, eligible, masi),
        "equal_weight_blend": evaluate(ensemble, eligible, masi),
    }

    fold_details = []
    for train_dates, test_dates in splits:
        train_end = calendar_dates.index(train_dates[-1])
        test_start = calendar_dates.index(test_dates[0])
        gap = test_start - train_end - 1
        if gap < max(purge, horizon):
            raise AssertionError("walk-forward split does not fully purge the target horizon")
        fold_details.append({
            "train_start": str(train_dates[0]),
            "train_end": str(train_dates[-1]),
            "test_start": str(test_dates[0]),
            "test_end": str(test_dates[-1]),
            "train_calendar_sessions": len(train_dates),
            "train_eligible_sessions": sum(d in set(eligible_dates) for d in train_dates),
            "test_calendar_sessions": len(test_dates),
            "test_eligible_sessions": sum(d in set(eligible_dates) for d in test_dates),
            "purge_gap_sessions": gap,
        })

    return {
        "status": "diagnostic_complete",
        "validation_type": "short_window_diagnostic_not_primary_validation",
        "configuration": {
            "initial_train_sessions": train_window,
            "purge_sessions": purge,
            "target_horizon_sessions": horizon,
            "test_interval_sessions": interval,
            "feature_lookback_sessions": MIN_FEATURE_HISTORY,
            "ridge_alpha_fallback": 10.0,
            "lightgbm_random_state": 0,
        },
        "coverage": {
            "eligible_sessions": len(eligible_dates),
            "eligible_rows": len(eligible),
            "tickers": int(eligible.index.get_level_values("ticker").nunique()),
            "first_eligible_date": str(eligible_dates[0]),
            "last_eligible_date": str(eligible_dates[-1]),
            "prediction_rows": {
                "ridge": len(ridge),
                "lightgbm": len(lightgbm),
                "equal_weight_blend": len(ensemble),
            },
        },
        "folds": fold_details,
        "metrics": metrics,
        "limitations": [
            "The short training window is diagnostic only and does not replace the primary 756-session validation design.",
            "A 252-session data gate does not establish predictive skill, profitability, or tradable capacity.",
            "The MSE universe is small and thinly traded; daily cross-sectional metrics can be noisy.",
            "Ridge uses the documented alpha fallback when nested tuning history is insufficient.",
            "Transaction costs, market impact, and executable liquidity are not inferred by this evaluation.",
        ],
    }
