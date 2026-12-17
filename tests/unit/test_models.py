import numpy as np
import pandas as pd
import pytest

from mse_quant.features.pipeline import build_features, feature_columns
from mse_quant.models.ensemble import blend, rolling_ic_weights, xs_standardize
from mse_quant.models.evaluation import evaluate_walk_forward
from mse_quant.models.training import make_lgbm_fit, make_ridge_fit
from mse_quant.models.validation import daily_ic, evaluate, train_test_splits, walk_forward


def test_split_purge_no_label_overlap():
    dates = list(range(1000))
    for tr, te in train_test_splits(dates, 756, 20, 20, 20):
        assert max(tr) + 20 < min(te)
        assert max(te) > max(tr)


def test_walk_forward_ridge_and_lgbm_run(synth):
    df = build_features(synth).dropna(subset=["y_z"])
    feats = feature_columns(df)
    kw = dict(train_window=200, purge=20, interval=20)
    pr = walk_forward(df, feats, make_ridge_fit(feats), **kw)
    pl = walk_forward(df, feats, make_lgbm_fit(feats), **kw)
    assert len(pr) > 0 and len(pl) > 0
    assert pr.index.get_level_values("date").min() > df.index.get_level_values("date").unique()[200 - 1]
    ens = blend({"ridge": pr, "lgbm": pl})
    m = evaluate(ens, df, synth.masi)
    assert set(m["gates"]) >= {"ic_positive", "ic_above_0.05"}


def test_ic_detects_signal():
    idx = pd.MultiIndex.from_product([pd.bdate_range("2021-01-01", periods=5), list("abcdef")], names=["date", "ticker"])
    y = pd.Series(np.tile(np.arange(6.0), 5), index=idx)
    assert daily_ic(y, y).mean() == 1.0


def test_blend_weights_and_fallback():
    idx = pd.MultiIndex.from_product([pd.bdate_range("2021-01-01", periods=2), list("abc")], names=["date", "ticker"])
    a = pd.Series([1., 2, 3, 3, 2, 1], index=idx)
    b = pd.Series([3., 2, 1, 1, 2, 3], index=idx)
    assert np.allclose(blend({"a": a, "b": b}).values, 0)
    assert rolling_ic_weights({"a": pd.Series([.1] * 5), "b": pd.Series([.1] * 5)}) == {"a": .5, "b": .5}
    assert abs(xs_standardize(a).groupby(level="date").mean()).max() < 1e-12


def test_short_window_evaluation_is_purged_and_out_of_sample(synth):
    # 252-session slice mirrors the current production gate; this is synthetic test data only.
    dates = synth.close.index[:252]
    panels = type(synth)(
        tr=synth.tr.loc[dates], close=synth.close.loc[dates], volume=synth.volume.loc[dates],
        genuine_ret=synth.genuine_ret.loc[dates], masi=synth.masi.loc[dates],
        turnover=synth.turnover.loc[dates],
    )
    frame = build_features(panels)
    # Missing eligible rows must not shrink the 20-session calendar purge.
    skipped_dates = panels.close.index[125:130]
    mask = frame.index.get_level_values("date").isin(skipped_dates)
    frame.loc[mask, "mom120_avail"] = 0.0
    report = evaluate_walk_forward(frame, panels.masi)
    assert report["status"] == "diagnostic_complete"
    assert report["validation_type"] == "short_window_diagnostic_not_primary_validation"
    assert report["coverage"]["eligible_sessions"] > 60
    assert report["coverage"]["prediction_rows"]["ridge"] > 0
    assert report["coverage"]["prediction_rows"]["lightgbm"] > 0
    assert len(report["folds"]) >= 2
    assert all(f["purge_gap_sessions"] == 20 for f in report["folds"])
    calendar_positions = {d: i for i, d in enumerate(panels.masi.index)}
    assert all(
        calendar_positions[pd.Timestamp(f["test_start"])] -
        calendar_positions[pd.Timestamp(f["train_end"])] - 1 == 20
        for f in report["folds"]
    )


def test_short_window_evaluation_refuses_missing_lookback(synth):
    frame = build_features(synth)
    frame["mom120_avail"] = 0.0
    with pytest.raises(ValueError, match="no labelled rows"):
        evaluate_walk_forward(frame, synth.masi)
