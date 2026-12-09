# SYNTHETIC TEST-ONLY DATA. Never used outside tests; no claim about real MSE behaviour.
import numpy as np
import pandas as pd
import pytest

from mse_quant.features.pipeline import Panels


@pytest.fixture(scope="session")
def synth():
    rng = np.random.default_rng(0)
    n, k = 420, 12
    dates = pd.bdate_range("2020-01-01", periods=n)
    tk = [f"T{i:02d}" for i in range(k)]
    ret = pd.DataFrame(rng.normal(0.0005, 0.02, (n, k)), index=dates, columns=tk)
    close = 100 * (1 + ret).cumprod()
    vol = pd.DataFrame(rng.integers(0, 3000, (n, k)), index=dates, columns=tk).astype(float)
    gen = ret.where(vol > 0)
    masi = pd.Series(1000 * np.cumprod(1 + rng.normal(0.0004, 0.01, n)), index=dates)
    p = Panels(tr=close, close=close, volume=vol, genuine_ret=gen, masi=masi, turnover=close * vol)
    return p
