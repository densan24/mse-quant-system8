"""Daily workflow. `python run_daily.py --once` or `--schedule` (default 16:45 Africa/Blantyre, see config/settings.yaml)."""
from __future__ import annotations

import argparse
import os
import time
from pathlib import Path
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

import yaml
from loguru import logger

from mse_quant import pipeline
from mse_quant.data.backfill import coverage_report
from mse_quant.data.database import connect, migrate
from mse_quant.data.validation import validate_quotes
from mse_quant.features.pipeline import build_features
from mse_quant.ingestion.source_registry import load_sources, require_verified
from mse_quant.monitoring import health_checks as H
from mse_quant.monitoring.alerts import alert
from mse_quant.monitoring.logging import setup_logging
from mse_quant.portfolio.risk_profiles import load_profiles
from mse_quant.portfolio.transaction_costs import CostConfigError, load_schedule


def retry(fn, n=3, base=2.0):
    for i in range(n):
        try:
            return fn()
        except Exception:
            if i == n - 1:
                raise
            time.sleep(base ** i)

def run_once(cfg: dict) -> dict:
    results: dict[str, str] = {}
    failures: list[str] = []
    def step(name, fn):
        try:
            out = fn(); results[name] = "ok"; return out
        except Exception as e:
            results[name] = f"FAILED: {type(e).__name__}: {e}"; failures.append(name)
            logger.error("step {} failed: {}", name, e)
    con = connect(os.getenv("MSE_DB_PATH", cfg["database"]["path"]))
    step("init_db", lambda: migrate(con))
    srcs = load_sources()
    health = {"db": H.db_health(con), "scrapers": H.scraper_health(srcs), "freshness": H.data_freshness(con)}
    logger.info("health {}", health)
    # 3-8: retrieval/parse/validate/insert. Needs verified sources; otherwise recorded as a precise blocker.
    def _ingest():
        require_verified("mse_daily", srcs)
        from mse_quant.ingestion.ingest_mse import run as ingest_run
        con.close()  # single-writer DuckDB: ingestion opens its own connection
        try:
            return ingest_run(os.getenv("MSE_DB_PATH", cfg["database"]["path"]))
        finally:
            pass
    step("retrieve_mse", lambda: retry(_ingest, n=2))
    con = connect(os.getenv("MSE_DB_PATH", cfg["database"]["path"]))
    step("retrieve_rbm", lambda: retry(lambda: require_verified("rbm_tbills", srcs)))
    sessions = con.execute("SELECT count(DISTINCT trade_date) FROM raw_daily_quotes").fetchone()[0]
    min_sessions = cfg.get("model", {}).get("min_sessions_to_train", 252)
    panels = step("load_panels", lambda: pipeline.load_panels(con))
    if sessions < min_sessions:
        results["model"] = f"BLOCKED: {sessions} genuine trading session(s) stored; need >= {min_sessions} before any training/prediction"
        panels = None
    if panels is not None:
        q = con.execute("SELECT * FROM raw_daily_quotes").df()
        issues = validate_quotes(q, cfg["validation"]["extreme_move_flag_pct"])
        logger.info("validation: {} issues ({} errors)", len(issues), sum(i.severity == "error" for i in issues))
        df = step("features", lambda: build_features(panels))
        if df is not None:
            step("train", lambda: pipeline.train_and_store(con, df))
            from mse_quant.features import liquidity as L
            adv = L.adv20(L.traded_value(panels.turnover, panels.close, panels.volume)).iloc[-1]
            preds = step("predict", lambda: pipeline.predict_and_store(con, df, adv))
            if preds is not None:
                try:
                    costs = load_schedule()
                    prof = load_profiles()["moderate"]
                    step("portfolio", lambda: pipeline.construct(con, panels, preds, prof, 5_000_000, {}, 5_000_000, costs))
                except CostConfigError as e:
                    results["portfolio"] = f"BLOCKED: {e}"; failures.append("portfolio")
    else:
        results.setdefault("features", "skipped: insufficient or missing panel data")
    results["coverage"] = str(coverage_report(con)["quotes"])
    health["model"] = H.model_health(con)
    if failures:
        alert("MSE quant daily run: issues", "\n".join(f"{k}: {v}" for k, v in results.items() if "FAILED" in v or "BLOCKED" in v))
    logger.info("run summary {}", results)
    return results

def next_run(tzname: str, hhmm: str) -> datetime:
    tz = ZoneInfo(tzname); now = datetime.now(tz)
    h, m = map(int, hhmm.split(":"))
    t = now.replace(hour=h, minute=m, second=0, microsecond=0)
    return t if t > now else t + timedelta(days=1)

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true"); ap.add_argument("--schedule", action="store_true")
    ap.add_argument("--config", default="config/settings.yaml")
    a = ap.parse_args()
    cfg = yaml.safe_load(Path(a.config).read_text())
    setup_logging()
    if a.schedule:
        while True:
            t = next_run(cfg["schedule"]["timezone"], cfg["schedule"]["time"])
            logger.info("next run at {}", t)
            time.sleep(max(0, (t - datetime.now(t.tzinfo)).total_seconds()))
            run_once(cfg)
    else:
        print(run_once(cfg))

if __name__ == "__main__":
    main()
