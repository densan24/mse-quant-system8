import numpy as np
import pandas as pd

from mse_quant.features.pipeline import build_features, feature_columns
from mse_quant.models.ensemble import blend, rolling_ic_weights, xs_standardize
from mse_quant.models.training import make_lgbm_fit, make_ridge_fit
from mse_quant.models.validation import daily_ic, evaluate, train_test_splits, walk_forward


def test_split_purge_no_label_overlap():
    dates = list(range(1000))
    for tr, te in train_test_splits(dates, 756, 20, 20, 20):
        assert max(tr) + 20 < min(te)          # label of last train row realised before first test date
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
    assert set(m["gates"]) >= {"ic_positive", "ic_above_0.05"}   # synthetic noise: only structure checked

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
