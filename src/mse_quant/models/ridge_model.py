from __future__ import annotations

import numpy as np
from sklearn.linear_model import Ridge


def make_ridge(alpha: float = 10.0) -> Ridge:
    return Ridge(alpha=alpha)

DEFAULT_ALPHAS = (0.1, 1.0, 10.0, 100.0, 1000.0)

def fit_ridge(X: np.ndarray, y: np.ndarray, alpha: float) -> Ridge:
    return make_ridge(alpha).fit(X, y)
