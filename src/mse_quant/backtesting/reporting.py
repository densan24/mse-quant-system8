from __future__ import annotations

import json

from .metrics import perf_metrics


def summarize(result: dict, bench=None, rf=None) -> dict:
    m = perf_metrics(result["returns"], bench, rf)
    m.update({"turnover_x_capital": result["turnover"], "total_costs_mwk": result["total_costs"]})
    return m

def to_json(m: dict) -> str:
    return json.dumps(m, default=float, indent=2)
