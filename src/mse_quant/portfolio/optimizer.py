"""max  w'a - lam w'Sw - gamma ||w - w_prev||_1   (a, S on the same 20-day horizon).
Infeasible/failed solves raise OptimizationError; nothing is substituted."""
from __future__ import annotations

from dataclasses import dataclass, field

import cvxpy as cp
import numpy as np
import pandas as pd

from .covariance import nearest_psd
from .risk_profiles import RiskProfile


class OptimizationError(RuntimeError):
    pass

@dataclass
class OptResult:
    weights: pd.Series
    tbill_cash_weight: float
    status: str
    objective: float
    caps: pd.Series
    warnings: list[str] = field(default_factory=list)

def liquidity_caps(adv_mwk: pd.Series, capital_mwk: float, max_weight: float, adv_fraction: float = 0.20) -> pd.Series:
    """w_i <= min(max_weight, adv_fraction * ADV_i / capital). ADV and capital both in MWK."""
    if not np.isfinite(capital_mwk) or capital_mwk <= 0:
        raise ValueError("capital_mwk must be a positive MWK amount")
    if (adv_mwk < 0).any() or adv_mwk.isna().any():
        raise ValueError("ADV must be finite and >= 0 (MWK)")
    return np.minimum(max_weight, adv_fraction * adv_mwk / capital_mwk)

def optimize(alpha: pd.Series, cov: pd.DataFrame, adv_mwk: pd.Series, capital_mwk: float, profile: RiskProfile,
             w_prev: pd.Series | None = None, gamma: float = 0.0, sectors: pd.Series | None = None,
             adv_fraction: float = 0.20, min_trade: float = 0.0, min_equity: float = 0.0, tol: float = 1e-7) -> OptResult:
    tk = list(cov.index)
    if not tk:
        raise OptimizationError("zero eligible counters")
    missing = [t for t in tk if t not in alpha.index or t not in adv_mwk.index]
    if missing:
        raise OptimizationError(f"missing alpha/ADV for {missing}")
    a = alpha.reindex(tk).values.astype(float)
    if not np.isfinite(a).all():
        raise OptimizationError("non-finite alpha")
    S = nearest_psd(cov.values.astype(float))
    caps = liquidity_caps(adv_mwk.reindex(tk), capital_mwk, profile.max_weight, adv_fraction)
    wp = (w_prev.reindex(tk).fillna(0.0).values if w_prev is not None else np.zeros(len(tk)))
    max_eq = min(profile.max_equity, 1 - profile.min_tbill_cash)
    w = cp.Variable(len(tk))
    obj = w @ a - profile.risk_aversion * cp.quad_form(w, cp.psd_wrap(S)) - gamma * cp.norm1(w - wp)
    cons = [w >= 0, w <= caps.values, cp.sum(w) <= max_eq, cp.sum(w) >= min_equity]
    if sectors is not None:
        sec = sectors.reindex(tk)
        for s in sec.dropna().unique():
            cons.append(cp.sum(w[np.where(sec.values == s)[0]]) <= profile.sector_cap)
    prob = cp.Problem(cp.Maximize(obj), cons)
    try:
        prob.solve(solver=cp.CLARABEL)
    except cp.SolverError as e:
        raise OptimizationError(f"solver failure: {e}") from e
    if prob.status not in ("optimal", "optimal_inaccurate"):
        raise OptimizationError(f"optimization {prob.status}: constraints cannot be satisfied or problem unbounded")
    x = np.clip(w.value, 0, None)
    x[x < tol] = 0.0
    warns = []
    if min_trade > 0:
        small = np.abs(x - wp) < min_trade
        x = np.where(small, wp, x)
        warns.append("min-trade threshold applied; constraints re-verified")
    ws = pd.Series(x, index=tk)
    if (ws > caps + 1e-6).any() or ws.sum() > max_eq + 1e-6 or ws.sum() < min_equity - 1e-6:
        raise OptimizationError("post-processed weights violate constraints (e.g. existing holdings breach caps); "
                                "reduce holdings or relax limits")
    if prob.status == "optimal_inaccurate":
        warns.append("solver returned optimal_inaccurate")
    return OptResult(ws, float(1 - ws.sum()), prob.status, float(prob.value), caps, warns)
