"""Whole-share order blotter. Sells first, then buys within available cash after costs and liquidity caps.
Instruments are kept distinct: residual_cash (uninvested MWK) vs tbill_target (needs a separate T-bill purchase)."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import pandas as pd

from .allocation import target_shares
from .transaction_costs import CostSchedule


@dataclass
class Blotter:
    orders: pd.DataFrame
    residual_cash: float
    tbill_target_mwk: float
    total_costs: float
    post_trade_shares: dict[str, int]
    warnings: list[str] = field(default_factory=list)

def build_blotter(target_w: dict[str, float], prices: dict[str, float], holdings: dict[str, int], cash: float,
                  costs: CostSchedule, adv_mwk: dict[str, float] | None = None, adv_trade_fraction: float = 0.20,
                  tradable: dict[str, bool] | None = None) -> Blotter:
    if cash < 0:
        raise ValueError("cash must be >= 0")
    tickers = sorted(set(target_w) | set(holdings))
    for t in tickers:
        if holdings.get(t, 0) > 0 and not prices.get(t, 0) > 0:
            raise ValueError(f"no verified price for held ticker {t}")
    equity = sum(holdings.get(t, 0) * prices[t] for t in tickers if prices.get(t, 0) > 0)
    capital = cash + equity
    tgt = target_shares({t: target_w.get(t, 0.0) for t in tickers}, prices, capital)
    warns, rows = [], []
    qty = {}
    for t in tickers:
        cur = holdings.get(t, 0)
        want = tgt[t] - cur
        ok = (tradable or {}).get(t, True)
        if want != 0 and not ok:
            warns.append(f"{t}: not tradable (suspended/no quote); trade rejected")
            want = 0
        if want != 0 and adv_mwk is not None:
            cap_val = adv_trade_fraction * adv_mwk.get(t, 0.0)
            max_sh = int(math.floor(cap_val / prices[t])) if prices.get(t, 0) > 0 else 0
            if abs(want) > max_sh:
                warns.append(f"{t}: trade of {abs(want)} sh exceeds liquidity cap ({max_sh}); reduced")
                want = int(math.copysign(max_sh, want))
        qty[t] = want
    avail = cash
    total_costs = 0.0
    for t in tickers:                       # sells
        if qty[t] < 0:
            v = -qty[t] * prices[t]
            c = costs.cost(v)
            avail += v - c; total_costs += c
    for t in sorted((t for t in tickers if qty[t] > 0), key=lambda x: -target_w.get(x, 0)):   # buys
        n = qty[t]
        while n > 0 and n * prices[t] + costs.cost(n * prices[t]) > avail + 1e-9:
            n -= 1
        if n < qty[t]:
            warns.append(f"{t}: buy reduced {qty[t]} -> {n} (insufficient cash after costs)")
        qty[t] = n
        if n:
            v = n * prices[t]; c = costs.cost(v)
            avail -= v + c; total_costs += c
    post = {}
    for t in tickers:
        cur = holdings.get(t, 0)
        n = qty[t]
        v = abs(n) * prices.get(t, 0.0)
        rows.append({"ticker": t, "action": "BUY" if n > 0 else "SELL" if n < 0 else "HOLD", "shares": abs(n),
                     "est_price": prices.get(t), "trade_value": v, "est_cost": costs.cost(v),
                     "post_shares": cur + n})
        post[t] = cur + n
    if avail < -1e-6:
        raise RuntimeError("blotter exceeded cash")  # should be unreachable
    eq_post = sum(post[t] * prices[t] for t in tickers if prices.get(t, 0) > 0)
    tbill = max(0.0, capital * (1 - sum(target_w.values())))
    tbill = min(tbill, max(avail, 0.0))
    if not costs.verified:
        warns.append("transaction cost schedule is UNVERIFIED")
    return Blotter(pd.DataFrame(rows), float(avail), float(tbill), float(total_costs), post, warns)
