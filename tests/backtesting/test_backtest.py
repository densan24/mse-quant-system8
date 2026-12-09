import pandas as pd
import pytest

from mse_quant.backtesting.engine import run_backtest
from mse_quant.backtesting.metrics import perf_metrics
from mse_quant.portfolio.transaction_costs import CostSchedule


def test_metrics_known_values():
    r = pd.Series([0.01] * 252, index=pd.bdate_range("2021-01-01", periods=252))
    m = perf_metrics(r)
    assert m["max_drawdown"] == 0 and m["cagr"] == pytest.approx(1.01 ** 252 - 1, rel=1e-9)
    d = perf_metrics(pd.Series([0.1, -0.5, 0.1]))
    assert d["max_drawdown"] == pytest.approx(-0.5)

def test_backtest_executes_next_day_and_no_lookahead(synth):
    close, vol = synth.close.iloc[:120], synth.volume.iloc[:120] + 1
    seen = []
    def sig(d):
        seen.append(d)
        return {"T00": 0.5}
    res = run_backtest(close, vol, sig, CostSchedule(0.01, 0, 0, 0), 1e7, rebalance_every=20, slippage_bps=50)
    assert res["trades"].date.min() > seen[0]              # trades strictly after first decision date
    assert (res["trades"].shares % 1 == 0).all()
    assert res["equity"].iloc[0] == 1e7 and res["total_costs"] > 0

def test_untraded_day_blocks_execution(synth):
    close, vol = synth.close.iloc[:60], synth.volume.iloc[:60] + 1
    vol = vol.copy(); vol.iloc[1, :] = 0                   # day after first decision: no trading
    res = run_backtest(close, vol, lambda d: {"T00": 0.5}, CostSchedule(0, 0, 0, 0), 1e7, rebalance_every=100)
    assert res["trades"].empty
