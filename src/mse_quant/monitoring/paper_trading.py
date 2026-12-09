"""Shadow mode. Records SIMULATED trades/NAV only; nothing is sent to any broker."""
from __future__ import annotations

import json

import pandas as pd

MIN_DAYS = 30

def record_day(con, portfolio_id: str, d, blotter, weights: dict, nav: float, masi: float | None, model_ic: float | None,
               slippage_bps: float) -> None:
    for _, r in blotter.orders.iterrows():
        con.execute("INSERT OR REPLACE INTO paper_trades VALUES (?,?,?,?,?,?,?,?,TRUE)",
                    [d, portfolio_id, r.ticker, r.action, int(r.shares), r.est_price, slippage_bps, r.est_cost])
    con.execute("INSERT OR REPLACE INTO paper_nav VALUES (?,?,?,?,?,?,?,?)",
                [d, portfolio_id, nav, blotter.residual_cash, blotter.tbill_target_mwk, masi, model_ic, json.dumps(weights)])

def status(con, portfolio_id: str) -> dict:
    n = con.execute("SELECT nav_date FROM paper_nav WHERE portfolio_id=? ORDER BY nav_date", [portfolio_id]).df()
    if n.empty:
        return {"days_recorded": 0, "calendar_days": 0, "complete": False}
    span = (pd.Timestamp(n.nav_date.max()) - pd.Timestamp(n.nav_date.min())).days
    return {"days_recorded": len(n), "calendar_days": span, "complete": len(n) >= MIN_DAYS and span >= MIN_DAYS}
