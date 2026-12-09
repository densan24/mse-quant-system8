import pandas as pd

from mse_quant.features.pipeline import Panels, build_features, feature_columns, winsorize_z


def _trunc(p, T):
    f = lambda x: x.loc[:T] if x is not None and not isinstance(x, pd.Series) or x is None else x.loc[:T]
    return Panels(tr=f(p.tr), close=f(p.close), volume=f(p.volume), genuine_ret=f(p.genuine_ret), masi=p.masi.loc[:T], turnover=f(p.turnover))

def test_features_have_no_lookahead(synth):
    full = build_features(synth)
    T = synth.close.index[300]
    part = build_features(_trunc(synth, T))
    feats = feature_columns(full)
    a = full.loc[part.index, feats]
    pd.testing.assert_frame_equal(a, part[feats], check_exact=False, atol=1e-10)

def test_future_perturbation_does_not_change_past_features(synth):
    T = synth.close.index[250]
    base = build_features(synth)
    p2 = Panels(**synth.__dict__)
    p2.tr = synth.tr.copy(); p2.tr.loc[synth.tr.index > T] *= 5
    p2.close = p2.tr
    pert = build_features(p2)
    cols = feature_columns(base)
    idx = base.index[base.index.get_level_values("date") <= T]
    pd.testing.assert_frame_equal(base.loc[idx, ["mom20", "mom60"]], pert.loc[idx, ["mom20", "mom60"]], atol=1e-9)
    assert set(cols)

def test_target_nan_until_horizon_elapsed(synth):
    f = build_features(synth)
    last = synth.close.index[-20:]
    assert f.loc[f.index.get_level_values("date").isin(last), "y_raw"].isna().all()
    assert f.loc[f.index.get_level_values("date") == synth.close.index[0], "y_raw"].notna().all()

def test_target_definition(synth):
    f = build_features(synth)
    d, t = synth.close.index[10], "T03"
    exp = synth.tr[t].iloc[30] / synth.tr[t].iloc[10] - 1 - (synth.masi.iloc[30] / synth.masi.iloc[10] - 1)
    assert abs(f.loc[(d, t), "y_raw"] - exp) < 1e-12

def test_winsorize_z_cross_section():
    df = pd.DataFrame([[1, 2, 3, 4, 100.0]], columns=list("abcde"))
    z = winsorize_z(df)
    assert abs(z.mean(axis=1).iloc[0]) < 1e-9 and abs(z.std(axis=1).iloc[0] - 1) < 1e-9
