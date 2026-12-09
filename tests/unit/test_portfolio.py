import numpy as np
import pandas as pd
import pytest

from mse_quant.portfolio.blotter import build_blotter
from mse_quant.portfolio.covariance import estimate_cov
from mse_quant.portfolio.optimizer import OptimizationError, liquidity_caps, optimize
from mse_quant.portfolio.risk_profiles import load_profiles
from mse_quant.portfolio.transaction_costs import CostConfigError, CostSchedule, load_schedule

COSTS = CostSchedule(0.01, 0.001, 0.0005, 0.0, source="TEST ONLY", verified=False)
PROF = load_profiles("config/risk_profiles.yaml")

def _setup(n=6, adv=5e7):
    tk = [f"T{i}" for i in range(n)]
    cov = pd.DataFrame(np.eye(n) * 0.02, index=tk, columns=tk)
    alpha = pd.Series(np.linspace(0.05, 0.0, n), index=tk)
    return tk, cov, alpha, pd.Series(adv, index=tk)

def test_cov_excludes_short_history_and_psd(synth):
    r = synth.genuine_ret.copy()
    r.iloc[:, 0] = np.nan
    res = estimate_cov(r)
    assert "T00" in res.excluded
    assert np.linalg.eigvalsh(res.cov.values).min() > 0

def test_stale_not_low_risk():
    rng = np.random.default_rng(1)
    r = pd.DataFrame(rng.normal(0, .02, (252, 3)), columns=list("abc"))
    r.loc[r.index[:200], "c"] = np.nan          # stale -> NaN (not 0)
    res = estimate_cov(r, min_obs=40)
    assert res.cov.loc["c", "c"] >= 0.5 ** 2 * np.median(np.diag(res.cov)) - 1e-12

@pytest.mark.parametrize("name", ["conservative", "moderate", "aggressive"])
def test_optimizer_constraints(name):
    tk, cov, alpha, adv = _setup()
    p = PROF[name]
    res = optimize(alpha, cov, adv, 5_000_000, p, sectors=pd.Series(["x"] * 3 + ["y"] * 3, index=tk))
    assert res.weights.sum() <= min(p.max_equity, 1 - p.min_tbill_cash) + 1e-6
    assert (res.weights <= p.max_weight + 1e-6).all() and (res.weights >= 0).all()
    assert abs(res.tbill_cash_weight - (1 - res.weights.sum())) < 1e-9

def test_negative_alpha_goes_to_tbills():
    tk, cov, alpha, adv = _setup()
    res = optimize(-alpha.abs() - 0.01, cov, adv, 5e6, PROF["moderate"])
    assert res.weights.sum() < 1e-6

@pytest.mark.parametrize("cap", [5e5, 5e8])
def test_portfolio_size_extremes(cap):
    tk, cov, alpha, adv = _setup(adv=2e6)
    res = optimize(alpha, cov, adv, cap, PROF["aggressive"])
    assert (res.weights <= res.caps + 1e-9).all()
    if cap == 5e8:
        assert res.weights.sum() < 0.05     # illiquid vs size

def test_infeasible_raises():
    tk, cov, alpha, adv = _setup()
    with pytest.raises(OptimizationError):
        optimize(alpha, cov, adv, 5e6, PROF["conservative"], min_equity=0.9)

def test_zero_eligible_and_bad_units():
    with pytest.raises(OptimizationError):
        optimize(pd.Series(dtype=float), pd.DataFrame(), pd.Series(dtype=float), 1e6, PROF["moderate"])
    with pytest.raises(ValueError):
        liquidity_caps(pd.Series([1.0]), 0, 0.2)

def test_cost_config_refuses_null():
    with pytest.raises(CostConfigError):
        load_schedule("config/transaction_costs.yaml")

def test_blotter_integers_cash_and_actions():
    px = {"A": 103.0, "B": 250.0, "C": 17.0}
    b = build_blotter({"A": .3, "B": .3, "C": .0}, px, {"C": 100}, 1_000_000, COSTS)
    o = b.orders.set_index("ticker")
    assert (o.shares % 1 == 0).all() and o.loc["C", "action"] == "SELL"
    assert b.residual_cash >= 0 and o.loc["A", "action"] == "BUY"
    assert any("UNVERIFIED" in w for w in b.warnings)

def test_blotter_never_exceeds_cash():
    b = build_blotter({"A": 1.0}, {"A": 10.0}, {}, 1000.0, COSTS)
    n = b.orders.set_index("ticker").loc["A", "shares"]
    assert n * 10 + COSTS.cost(n * 10) <= 1000.0 and b.residual_cash >= 0

def test_blotter_liquidity_and_suspension():
    b = build_blotter({"A": .5, "B": .5}, {"A": 10., "B": 10.}, {}, 1e6, COSTS, adv_mwk={"A": 1000., "B": 1e9}, tradable={"B": False})
    o = b.orders.set_index("ticker")
    assert o.loc["A", "shares"] <= 20 and o.loc["B", "shares"] == 0 and len(b.warnings) >= 2

def test_tiny_trade_rounds_to_zero():
    b = build_blotter({"A": .001}, {"A": 500.}, {}, 1000.0, COSTS)
    assert b.orders.set_index("ticker").loc["A", "shares"] == 0
