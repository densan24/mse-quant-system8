from __future__ import annotations

import numpy as np

from .lightgbm_model import fit_lgbm
from .ridge_model import DEFAULT_ALPHAS, fit_ridge
from .validation import tune_ridge_nested


def make_ridge_fit(feats, alphas=DEFAULT_ALPHAS):
    def f(train):
        a = tune_ridge_nested(train, feats, alphas)
        return fit_ridge(train[feats].values, train["y_z"].values, a)
    return f

def make_lgbm_fit(feats, params=None):
    def f(train):
        return fit_lgbm(train[feats].values, train["y_z"].values, params)
    return f

def sanitize(X):
    return np.nan_to_num(X, nan=0.0, posinf=0.0, neginf=0.0)
