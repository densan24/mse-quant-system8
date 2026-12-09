# SYNTHETIC TEST-ONLY database; verifies plumbing, not market behaviour.
import numpy as np
import pandas as pd
import pytest

from mse_quant import pipeline
from mse_quant.data.backfill import coverage_report
from mse_quant.data.database import connect, migrate
from mse_quant.features.pipeline import build_features
from mse_quant.monitoring import health_checks as H
from mse_quant.monitoring import paper_trading as PT
from mse_quant.portfolio.risk_profiles import load_profiles
from mse_quant.portfolio.transaction_costs import CostSchedule
from mse_quant.utils.export import to_csv_bytes, to_pdf_bytes


@pytest.fixture()
def db(synth, tmp_path, monkeypatch):
    monkeypatch.setattr(pipeline, "MODEL_DIR", tmp_path / "m")
    con = connect(":memory:"); migrate(con)
    c, v = synth.close, synth.volume
    long = pd.DataFrame({"trade_date": np.repeat(c.index.values, c.shape[1]), "ticker": np.tile(c.columns, len(c)),
                         "close": c.values.ravel(), "volume": v.values.ravel().astype("int64"), "turnover_mwk": (c * v).values.ravel()})
    long["open"] = long["high"] = long["low"] = long["close"]
    con.execute("INSERT INTO raw_daily_quotes(trade_date,ticker,open,high,low,close,volume,turnover_mwk) SELECT trade_date,ticker,open,high,low,close,volume,turnover_mwk FROM long")
    m = pd.DataFrame({"index_date": synth.masi.index, "masi": synth.masi.values})  # noqa: F841 (read by DuckDB replacement scan)
    con.execute("INSERT INTO masi_index(index_date,masi) SELECT index_date,masi FROM m")  # noqa: F841
    return con

def test_full_flow(db):
    panels = pipeline.load_panels(db)
    df = build_features(panels)
    assert pipeline.train_and_store(db, df)["status"] == "ok"
    from mse_quant.features import liquidity as L
    adv = L.adv20(L.traded_value(panels.turnover, panels.close, panels.volume)).iloc[-1]
    preds = pipeline.predict_and_store(db, df, adv)
    assert len(preds) > 0 and db.execute("SELECT count(*) FROM model_predictions").fetchone()[0] == len(preds)
    costs = CostSchedule(0.01, 0.001, 0, 0, source="TEST ONLY")
    res, blot, cov = pipeline.construct(db, panels, preds, load_profiles()["moderate"], 5e6, {}, 5e6, costs)
    assert blot.residual_cash >= 0 and (blot.orders.shares % 1 == 0).all()
    assert H.model_health(db)["ok"] and H.db_health(db)["ok"]
    PT.record_day(db, "p", panels.close.index[-1].date(), blot, res.weights.to_dict(), 5e6, None, None, 50)
    assert PT.status(db, "p")["complete"] is False       # one day != 30-60 day period
    assert coverage_report(db)["quotes"]["n_dates"] == len(panels.close)
    assert to_pdf_bytes(blot.orders, "t")[:4] == b"%PDF" and to_csv_bytes(blot.orders)
