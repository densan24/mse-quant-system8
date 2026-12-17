"""Run a purged walk-forward diagnostic against a real MSE Quant DuckDB.

Example on Railway's service filesystem:
    PYTHONPATH=src python scripts/evaluate_models.py --db /data/mse.duckdb
"""
from __future__ import annotations

import argparse
import json
import math
import os
from datetime import UTC, datetime
from pathlib import Path

from mse_quant.data.database import connect
from mse_quant.features.pipeline import build_features
from mse_quant.models.evaluation import evaluate_walk_forward
from mse_quant.pipeline import load_panels


def json_safe(value):
    if isinstance(value, dict):
        return {key: json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", default=os.getenv("MSE_DB_PATH", "data/database/mse.duckdb"))
    parser.add_argument("--min-sessions", type=int, default=252)
    parser.add_argument("--output", default=None, help="Optional JSON report path")
    args = parser.parse_args()
    db_path = Path(args.db).expanduser()
    if not db_path.is_file():
        raise SystemExit(f"BLOCKED: database file does not exist: {db_path}")

    con = connect(db_path)
    try:
        sessions, first_date, last_date = con.execute(
            "SELECT count(DISTINCT trade_date), min(trade_date), max(trade_date) FROM raw_daily_quotes"
        ).fetchone()
        if sessions < args.min_sessions:
            raise SystemExit(
                f"BLOCKED: database has {sessions} genuine quote sessions; "
                f"{args.min_sessions} required before evaluation"
            )
        masi_sessions = con.execute("SELECT count(DISTINCT index_date) FROM masi_index").fetchone()[0]
        if masi_sessions < args.min_sessions:
            raise SystemExit(
                f"BLOCKED: database has {masi_sessions} MASI index observations; "
                f"{args.min_sessions} required for benchmark-return evaluation"
            )
        tickers = con.execute("SELECT count(DISTINCT ticker) FROM raw_daily_quotes").fetchone()[0]
        panels = load_panels(con)
        if panels is None:
            raise SystemExit("BLOCKED: market panels or MASI history are unavailable")
        frame = build_features(panels)
        report = evaluate_walk_forward(frame, panels.masi)
        report["database"] = {
            "path": str(db_path),
            "distinct_quote_sessions": int(sessions),
            "masi_index_observations": int(masi_sessions),
            "first_quote_date": str(first_date),
            "last_quote_date": str(last_date),
            "tickers": int(tickers),
        }
        report["generated_at_utc"] = datetime.now(UTC).isoformat()
    finally:
        con.close()

    payload = json.dumps(json_safe(report), indent=2, default=str, allow_nan=False)
    if args.output:
        output = Path(args.output)
    else:
        stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
        output = db_path.parent / "evaluations" / f"walk-forward-{stamp}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(payload + "\n", encoding="utf-8")
    print(payload)
    print(f"Report written to {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
