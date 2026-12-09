from __future__ import annotations

import lightgbm as lgb

DEFAULT_PARAMS = dict(max_depth=2, num_leaves=4, min_child_samples=30, learning_rate=0.03,
                      n_estimators=200, subsample=0.8, subsample_freq=1, colsample_bytree=0.8,
                      random_state=0, verbose=-1, n_jobs=1)

def fit_lgbm(X, y, params: dict | None = None) -> lgb.LGBMRegressor:
    p = {**DEFAULT_PARAMS, **(params or {})}
    return lgb.LGBMRegressor(**p).fit(X, y)
