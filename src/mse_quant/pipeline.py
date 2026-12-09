"""DB -> panels -> features -> models -> predictions -> portfolio -> blotter. Shared by run_daily and the dashboard."""
from __future__ import annotations

import json
import uuid
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from loguru import logger

from mse_quant.data.cleaning import add_valuation_series
from mse_quant.data.corporate_actions import adjust_ticker
from mse_quant.features.pipeline import Panels, feature_columns
from mse_quant.models.ensemble import blend
from mse_quant.models.lightgbm_model import fit_lgbm
from mse_quant.models.ridge_model import DEFAULT_ALPHAS, fit_ridge
from mse_quant.models.validation import tune_ridge_nested
from mse_quant.portfolio.blotter import build_blotter
from mse_quant.portfolio.covariance import estimate_cov
from mse_quant.portfolio.optimizer import optimize
from mse_quant.portfolio.risk_profiles import RiskProfile

MODEL_DIR = Path("data/processed/models")

def load_panels(con) -> Panels | None:
    q = con.execute("SELECT * FROM raw_daily_quotes ORDER BY trade_date").df()
    if q.empty:
        return None
    q["trade_date"] = pd.to_datetime(q.trade_date)
    acts = con.execute("SELECT * FROM corporate_actions").df()
    tr, gr = {}, {}
    for t, g in q.groupby("ticker"):
        v = add_valuation_series(g)
        a = adjust_ticker(v.assign(close=v["valuation_price"]), acts[acts.ticker == t])
        a.index = v.index
        # TR index built on marked prices; genuine returns kept NaN on stale days
        tr[t] = pd.Series(a["tr_index"].values, index=pd.to_datetime(v["trade_date"]).values)
        adj_ratio = (a["adj_close"] / a["raw_close"]).values
        gr[t] = pd.Series((v["genuine_return"].values), index=pd.to_datetime(v["trade_date"]).values)
        _ = adj_ratio
    w = lambda c: q.pivot(index="trade_date", columns="ticker", values=c)
    masi = con.execute("SELECT index_date, masi FROM masi_index ORDER BY index_date").df()
    if masi.empty:
        logger.warning("no MASI history; cannot build targets")
        return None
    masi_s = pd.Series(masi.masi.values, index=pd.to_datetime(masi.index_date.values))
    trw = pd.DataFrame(tr).reindex(w("close").index)
    return Panels(tr=trw, close=w("close"), volume=w("volume"), genuine_ret=pd.DataFrame(gr).reindex(trw.index),
                  masi=masi_s.reindex(trw.index).ffill(), turnover=w("turnover_mwk"), bid=w("bid_price"), ask=w("ask_price"),
                  bid_vol=w("bid_vol"), ask_vol=w("ask_vol"),
                  fundamentals=con.execute("SELECT * FROM fundamentals").df(),
                  macro=con.execute("SELECT * FROM macro_indicators").df())

def train_and_store(con, df: pd.DataFrame, min_rows: int = 300) -> dict:
    feats = feature_columns(df)
    lab = df.dropna(subset=["y_z"])
    run_id = uuid.uuid4().hex[:12]
    if len(lab) < min_rows:
        con.execute("INSERT INTO model_runs VALUES (?,now(),?,?,?,?,?,?)", [run_id, "ensemble", None, None, "{}", "{}", "insufficient_data"])
        return {"status": "insufficient_data", "rows": len(lab)}
    a = tune_ridge_nested(lab, feats, DEFAULT_ALPHAS)
    models = {"ridge": fit_ridge(lab[feats].values, lab["y_z"].values, a), "lgbm": fit_lgbm(lab[feats].values, lab["y_z"].values)}
    MODEL_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump({"models": models, "feats": feats}, MODEL_DIR / f"{run_id}.joblib")
    d = lab.index.get_level_values("date")
    con.execute("INSERT INTO model_runs VALUES (?,now(),?,?,?,?,?,?)",
                [run_id, "ensemble", d.min().date(), d.max().date(), json.dumps({"ridge_alpha": a}), "{}", "ok"])
    return {"status": "ok", "run_id": run_id}

def predict_and_store(con, df: pd.DataFrame, adv: pd.Series) -> pd.Series | None:
    r = con.execute("SELECT model_run_id FROM model_runs WHERE status='ok' ORDER BY run_ts DESC LIMIT 1").fetchone()
    if not r:
        return None
    pkg = joblib.load(MODEL_DIR / f"{r[0]}.joblib")
    d = df.index.get_level_values("date").max()
    cur = df[df.index.get_level_values("date") == d]
    preds = {n: pd.Series(m.predict(cur[pkg["feats"]].values), index=cur.index) for n, m in pkg["models"].items()}
    ens = blend(preds).droplevel("date")
    con.execute("DELETE FROM model_predictions WHERE run_date=?", [d.date()])
    rank = ens.rank(ascending=False).astype(int)
    for t, v in ens.items():
        con.execute("INSERT INTO model_predictions VALUES (?,?,?,?,?,?)", [d.date(), t, float(v), float(adv.get(t, np.nan)), int(rank[t]), r[0]])
    return ens

def construct(con, panels: Panels, preds: pd.Series, profile: RiskProfile, capital: float, holdings: dict, cash: float, costs,
              alpha_scale: float = 0.02, adv_fraction: float = 0.20):
    """preds are z-scores; alpha = alpha_scale * z (20-day return units; ASSUMPTION, configurable)."""
    from mse_quant.features import liquidity as L
    tv = L.traded_value(panels.turnover, panels.close, panels.volume)
    adv = L.adv20(tv).iloc[-1]
    cov = estimate_cov(panels.genuine_ret)
    elig = [t for t in cov.cov.index if t in preds.index]
    sec = con.execute("SELECT ticker, sector FROM fundamentals QUALIFY row_number() OVER (PARTITION BY ticker ORDER BY report_date DESC)=1").df()
    sectors = pd.Series(sec.sector.values, index=sec.ticker) if not sec.empty else None
    prices_s = panels.close.ffill().iloc[-1]
    prices = {t: float(prices_s[t]) for t in prices_s.index if pd.notna(prices_s[t])}
    w_prev = pd.Series({t: holdings.get(t, 0) * prices.get(t, 0) / capital for t in elig})
    res = optimize(preds.reindex(elig) * alpha_scale, cov.cov.loc[elig, elig], adv.reindex(elig).fillna(0), capital, profile,
                   w_prev=w_prev, gamma=costs.one_way_rate, sectors=sectors, adv_fraction=adv_fraction)
    traded_today = (panels.volume.iloc[-1] > 0).to_dict()
    blot = build_blotter(res.weights.to_dict(), prices, holdings, cash, costs, adv_mwk=adv.fillna(0).to_dict(), tradable=traded_today)
    return res, blot, cov
