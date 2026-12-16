"""Production API for the MSE Quant React application.

All market values come from the persistent DuckDB database. No demo or synthetic
observations are served by this API.
"""
from __future__ import annotations

import json
import os
import threading
import uuid
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Iterator

import duckdb
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, Field
from fastapi.staticfiles import StaticFiles

from mse_quant.data.database import connect, migrate
from mse_quant.data.status import MIN_MODEL_SESSIONS, quote_summary, retrieval_status
from mse_quant.ingestion.scheduler import scheduler_status, start_scheduler, stop_scheduler

DB_PATH = Path(os.getenv("MSE_DB_PATH", "/data/mse.duckdb"))
FRONTEND_DIST = Path(__file__).resolve().parents[3] / "frontend" / "dist"
_backfill_thread: threading.Thread | None = None


@contextmanager
def reader() -> Iterator[duckdb.DuckDBPyConnection]:
    if not DB_PATH.exists():
        raise HTTPException(status_code=503, detail="Market database has not been initialized")
    # Read-only by application convention; same-process DuckDB connections allow the
    # scheduler to write while API requests query committed snapshots.
    con = duckdb.connect(str(DB_PATH))
    try:
        yield con
    finally:
        con.close()


def _launch_2026_backfill() -> None:
    """Run opt-in historical imports once, in sequence, using the persistent volume."""
    global _backfill_thread
    jobs: list[tuple[int, int | None]] = []
    if os.getenv("MSE_BACKFILL_2026_ON_START") == "1":
        jobs.append((2026, None))

    logger = __import__("logging").getLogger("mse_quant.backfill")
    raw_2025_latest = os.getenv("MSE_BACKFILL_2025_LATEST", "0")
    try:
        latest_2025 = int(raw_2025_latest)
    except ValueError:
        logger.error("Ignoring invalid MSE_BACKFILL_2025_LATEST=%r", raw_2025_latest)
        latest_2025 = 0
    if latest_2025 < 0 or latest_2025 > 252:
        logger.error("Ignoring out-of-range MSE_BACKFILL_2025_LATEST=%s", latest_2025)
        latest_2025 = 0
    if latest_2025:
        jobs.append((2025, latest_2025))

    if not jobs:
        return

    def worker() -> None:
        from mse_quant.ingestion.sessions import run

        for year, latest in jobs:
            marker = DB_PATH.parent / f"mse-{year}-backfill-complete.json"
            if marker.exists():
                try:
                    saved = json.loads(marker.read_text())
                    if saved.get("complete") and saved.get("requested_latest") == latest:
                        logger.info("Skipping completed %s MSE backfill", year)
                        continue
                except (OSError, ValueError, AttributeError):
                    logger.warning("Could not read %s backfill marker; rerunning validated import", year)

            try:
                result = run(year, str(DB_PATH), apply=True, latest=latest)
                if result.get("complete"):
                    marker.write_text(json.dumps({
                        "complete": True,
                        "completed_at": result.get("updated_at"),
                        "year": year,
                        "requested_latest": latest,
                        "candidate_sessions": result.get("candidate_sessions"),
                        "written_sessions": result.get("written_count"),
                    }))
                    logger.info("Completed %s MSE backfill: %s sessions", year, result.get("written_count"))
                else:
                    logger.warning("%s MSE backfill remains partial: %s", year, result)
            except Exception:
                logger.exception("%s MSE historical backfill failed", year)

    _backfill_thread = threading.Thread(target=worker, name="mse-historical-backfill", daemon=True)
    _backfill_thread.start()


app = FastAPI(title="MSE Quant API", version="2.0.0")


@app.on_event("startup")
def startup() -> None:
    con = connect(DB_PATH)
    try:
        migrate(con)
    finally:
        con.close()
    start_scheduler(str(DB_PATH))
    _launch_2026_backfill()


@app.on_event("shutdown")
def shutdown() -> None:
    stop_scheduler()


@app.get("/api/health")
def health() -> dict:
    with reader() as con:
        return {"status": "ok", "database": "connected",
                "quote_rows": con.execute("SELECT count(*) FROM raw_daily_quotes").fetchone()[0],
                "scheduler": scheduler_status()}


@app.get("/api/schedule")
def schedule() -> dict:
    return scheduler_status()


@app.get("/api/summary")
def summary() -> dict:
    with reader() as con:
        result = quote_summary(con)
        index_count, index_latest = con.execute(
            "SELECT count(*), max(index_date) FROM masi_index"
        ).fetchone()
        result["latest_index"] = con.execute(
            "SELECT index_date, masi, dsi, fsi FROM masi_index ORDER BY index_date DESC LIMIT 1"
        ).fetchone()
        result["retrieval"] = retrieval_status(con)
        from mse_quant.monitoring.paper_trading import status as paper_status
        result["paper_trading"] = paper_status(con, "default")
        for source in result["retrieval"].values():
            if source.get("rows") is not None:
                source["rows"] = int(source["rows"])
        result["model"] = {"minimum_sessions": MIN_MODEL_SESSIONS,
                           "ready": result["sessions"] >= MIN_MODEL_SESSIONS}
        result["indices"] = {"rows": index_count, "latest_date": str(index_latest) if index_latest else None}
        if result["latest_index"]:
            result["latest_index"] = {"date": str(result["latest_index"][0]), "masi": result["latest_index"][1],
                                      "dsi": result["latest_index"][2], "fsi": result["latest_index"][3]}
        return result


@app.get("/api/quotes")
def quotes(ticker: str | None = None, start: date | None = None, end: date | None = None,
           limit: int = Query(100, ge=1, le=1000), offset: int = Query(0, ge=0)) -> dict:
    symbol = ticker.upper() if ticker else None
    params = [symbol, symbol, start, start, end, end]
    with reader() as con:
        total = con.execute(
            "SELECT count(*) FROM raw_daily_quotes "
            "WHERE (CAST(? AS VARCHAR) IS NULL OR ticker = ?) AND (CAST(? AS DATE) IS NULL OR trade_date >= ?) "
            "AND (CAST(? AS DATE) IS NULL OR trade_date <= ?)", params,
        ).fetchone()[0]
        rows = con.execute(
            "SELECT trade_date, ticker, open, high, low, close, volume, turnover_mwk "
            "FROM raw_daily_quotes WHERE (CAST(? AS VARCHAR) IS NULL OR ticker = ?) "
            "AND (CAST(? AS DATE) IS NULL OR trade_date >= ?) AND (CAST(? AS DATE) IS NULL OR trade_date <= ?) "
            "ORDER BY trade_date DESC, ticker LIMIT ? OFFSET ?",
            [*params, limit, offset],
        ).fetchall()
    cols = ["trade_date", "ticker", "open", "high", "low", "close", "volume", "turnover_mwk"]
    return {"total": total, "limit": limit, "offset": offset,
            "items": [dict(zip(cols, [str(r[0]), *r[1:]])) for r in rows]}


@app.get("/api/sessions")
def sessions(year: int = Query(2026, ge=2000, le=2100), limit: int = Query(500, ge=1, le=1000)) -> dict:
    with reader() as con:
        rows = con.execute(
            "SELECT trade_date, count(*) AS counters, sum(volume) AS volume, sum(turnover_mwk) AS turnover "
            "FROM raw_daily_quotes WHERE year(trade_date)=? GROUP BY trade_date ORDER BY trade_date DESC LIMIT ?",
            [year, limit],
        ).fetchall()
    return {"year": year, "items": [{"date": str(r[0]), "counters": r[1], "volume": r[2], "turnover_mwk": r[3]}
                                    for r in rows]}


@app.get("/api/securities")
def securities() -> dict:
    with reader() as con:
        rows = con.execute("""
          SELECT ticker, trade_date, close, volume, turnover_mwk FROM raw_daily_quotes
          QUALIFY row_number() OVER (PARTITION BY ticker ORDER BY trade_date DESC)=1
          ORDER BY ticker
        """).fetchall()
    return {"items": [{"ticker": r[0], "date": str(r[1]), "close": r[2], "volume": r[3], "turnover_mwk": r[4]}
                      for r in rows]}


@app.get("/api/macro")
def macro() -> dict:
    with reader() as con:
        frame = con.execute("SELECT * FROM macro_indicators ORDER BY date DESC").df()
    return {"items": json.loads(frame.to_json(orient="records", date_format="iso"))}


@app.get("/api/series")
def series(ticker: str = Query(..., min_length=1, max_length=12), limit: int = Query(252, ge=1, le=1000)) -> dict:
    with reader() as con:
        rows = con.execute(
            "SELECT trade_date, close, volume FROM raw_daily_quotes WHERE ticker=? ORDER BY trade_date DESC LIMIT ?",
            [ticker.upper(), limit],
        ).fetchall()
    rows.reverse()
    return {"ticker": ticker.upper(), "items": [{"date": str(r[0]), "close": r[1], "volume": r[2]} for r in rows]}


@app.get("/api/indices")
def indices(limit: int = Query(252, ge=1, le=1000)) -> dict:
    with reader() as con:
        rows = con.execute(
            "SELECT index_date, masi, dsi, fsi FROM masi_index ORDER BY index_date DESC LIMIT ?", [limit]
        ).fetchall()
    return {"items": [{"date": str(r[0]), "masi": r[1], "dsi": r[2], "fsi": r[3]} for r in reversed(rows)]}


@app.get("/api/ingestion")
def ingestion(limit: int = Query(50, ge=1, le=200)) -> dict:
    with reader() as con:
        rows = con.execute(
            "SELECT source, url, fetched_at, extraction_status, rows_parsed, message "
            "FROM ingestion_audit_log ORDER BY fetched_at DESC, id DESC LIMIT ?", [limit]
        ).fetchall()
    return {"items": [{"source": r[0], "url": r[1], "fetched_at": str(r[2]), "status": r[3],
                       "rows": r[4], "message": r[5]} for r in rows]}


@app.get("/api/backfill-status")
def backfill_status(year: int = Query(2026, ge=2000, le=2100)) -> dict:
    path = DB_PATH.parent / f"mse-{year}-backfill-status.json"
    marker = DB_PATH.parent / f"mse-{year}-backfill-complete.json"
    if marker.exists():
        return json.loads(marker.read_text())
    if path.exists():
        return json.loads(path.read_text())
    return {"year": year, "status": "not_started", "candidate_sessions": 0, "processed_sessions": 0}


@app.get("/api/portfolio")
def portfolio() -> dict:
    with reader() as con:
        rows = con.execute("SELECT DISTINCT portfolio_id FROM portfolio_holdings ORDER BY portfolio_id").fetchall()
    return {"items": [r[0] for r in rows], "note": "Only saved portfolio holdings are shown; no sample portfolios are generated."}



class PortfolioCostInput(BaseModel):
    brokerage_rate: float = Field(ge=0, le=1)
    mse_levy_rate: float = Field(ge=0, le=1)
    stamp_duty_rate: float = Field(ge=0, le=1)
    other_rate: float = Field(ge=0, le=1)
    source: str = Field(min_length=8, max_length=500)
    effective_date: date
    user_confirmed: bool = False


class PortfolioRequest(BaseModel):
    profile: str = "moderate"
    capital_mwk: float = Field(default=5_000_000, ge=500_000, le=500_000_000)
    cash_mwk: float = Field(default=5_000_000, ge=0)
    adv_fraction: float = Field(default=0.20, ge=0.05, le=0.50)
    alpha_scale: float = Field(default=0.02, ge=0.001, le=0.20)
    holdings: dict[str, int] = Field(default_factory=dict)
    cost_schedule: PortfolioCostInput | None = None


@app.get("/api/rankings")
def rankings() -> dict:
    with reader() as con:
        sessions_count = con.execute("SELECT count(DISTINCT trade_date) FROM raw_daily_quotes").fetchone()[0]
        if sessions_count < MIN_MODEL_SESSIONS:
            return {"items": [], "model_ready": False, "sessions": sessions_count,
                    "minimum_sessions": MIN_MODEL_SESSIONS}
        frame = con.execute(
            "SELECT run_date, ticker, predicted_excess_return, liquidity_score AS adv_mwk, risk_rank "
            "FROM model_predictions WHERE run_date=(SELECT max(run_date) FROM model_predictions) "
            "ORDER BY risk_rank"
        ).df()
    return {"items": json.loads(frame.to_json(orient="records", date_format="iso")),
            "model_ready": True, "sessions": sessions_count, "minimum_sessions": MIN_MODEL_SESSIONS}


@app.get("/api/backtests")
def backtests() -> dict:
    with reader() as con:
        frame = con.execute("SELECT * FROM backtest_results ORDER BY run_ts DESC").df()
    return {"items": json.loads(frame.to_json(orient="records", date_format="iso"))}


@app.get("/api/portfolio/config")
def portfolio_config() -> dict:
    from dataclasses import asdict
    from mse_quant.portfolio.risk_profiles import load_profiles
    from mse_quant.portfolio.transaction_costs import CostConfigError, load_schedule

    profiles = {name: asdict(profile) for name, profile in load_profiles().items()}
    try:
        costs = asdict(load_schedule())
        cost_status = {"available": True, "schedule": costs}
    except CostConfigError as exc:
        cost_status = {"available": False, "reason": str(exc)}
    return {"profiles": profiles, "costs": cost_status}


@app.post("/api/portfolio/construct")
def construct_portfolio(request: PortfolioRequest) -> dict:
    from mse_quant import pipeline
    from mse_quant.portfolio.optimizer import OptimizationError
    from mse_quant.portfolio.risk_profiles import load_profiles
    from mse_quant.portfolio.transaction_costs import CostConfigError, load_schedule

    profiles = load_profiles()
    if request.profile not in profiles:
        raise HTTPException(status_code=422, detail="Unknown risk profile")
    con = connect(DB_PATH)
    try:
        sessions_count = con.execute("SELECT count(DISTINCT trade_date) FROM raw_daily_quotes").fetchone()[0]
        if sessions_count < MIN_MODEL_SESSIONS:
            raise HTTPException(status_code=409, detail=f"Model training gate: {sessions_count} genuine sessions stored; {MIN_MODEL_SESSIONS} required")
        panels = pipeline.load_panels(con)
        if panels is None:
            raise HTTPException(status_code=409, detail="No sufficient genuine market panels are available yet")
        predictions = con.execute(
            "SELECT ticker, predicted_excess_return FROM model_predictions "
            "WHERE run_date=(SELECT max(run_date) FROM model_predictions)"
        ).df()
        if predictions.empty:
            raise HTTPException(status_code=409, detail="No validated model predictions are stored")
        try:
            if request.cost_schedule is not None:
                if not request.cost_schedule.user_confirmed:
                    raise HTTPException(status_code=422, detail="Confirm that the supplied rates were checked against the cited fee schedule")
                from mse_quant.portfolio.transaction_costs import CostSchedule
                fee = request.cost_schedule
                costs = CostSchedule(
                    fee.brokerage_rate, fee.mse_levy_rate, fee.stamp_duty_rate, fee.other_rate,
                    source=f"{fee.source} (effective {fee.effective_date}; user supplied)", verified=False,
                )
                user_cost_warning = "Transaction costs were user-supplied for this run and are not independently verified."
            else:
                costs = load_schedule()
                user_cost_warning = None
            result, blotter, covariance = pipeline.construct(
                con, panels, predictions.set_index("ticker").predicted_excess_return, profiles[request.profile],
                request.capital_mwk, {k.upper(): v for k, v in request.holdings.items()},
                request.cash_mwk, costs, request.alpha_scale, request.adv_fraction,
            )
        except (OptimizationError, CostConfigError, RuntimeError, ValueError) as exc:
            raise HTTPException(status_code=409, detail=f"{type(exc).__name__}: {exc}") from exc
        allocation = result.weights.rename("target_weight").rename_axis("ticker").reset_index()
        orders = blotter.orders
        response = {
            "as_of": str(panels.close.index[-1].date()),
            "profile": request.profile,
            "allocation": json.loads(allocation.to_json(orient="records")),
            "orders": json.loads(orders.to_json(orient="records")),
            "tbill_cash_weight": float(result.tbill_cash_weight),
            "residual_cash_mwk": float(blotter.residual_cash),
            "tbill_target_mwk": float(blotter.tbill_target_mwk),
            "estimated_costs_mwk": float(blotter.total_costs),
            "warnings": list(result.warnings) + list(blotter.warnings) + ([user_cost_warning] if user_cost_warning else []),
            "transaction_costs": {"source": costs.source, "verified": costs.verified,
                                  "one_way_rate": costs.one_way_rate},
            "excluded_from_covariance": list(covariance.excluded),
            "covariance_notes": list(covariance.notes),
        }
        rebalance_id = str(uuid.uuid4())
        con.execute(
            "INSERT INTO portfolio_rebalances(rebalance_id, as_of, portfolio_id, risk_profile, capital_mwk, status, details_json) "
            "VALUES (?,?,?,?,?,?,?)",
            [rebalance_id, panels.close.index[-1].date(), "default", request.profile, request.capital_mwk,
             "constructed", json.dumps(response, default=str)],
        )
        response["rebalance_id"] = rebalance_id
        return response
    finally:
        con.close()



@app.get("/api/portfolio/latest")
def latest_portfolio() -> dict:
    with reader() as con:
        row = con.execute(
            "SELECT rebalance_id, as_of, risk_profile, capital_mwk, status, details_json "
            "FROM portfolio_rebalances ORDER BY as_of DESC, rebalance_id DESC LIMIT 1"
        ).fetchone()
    if not row:
        return {"item": None}
    details = json.loads(row[5]) if row[5] else {}
    details.update({"rebalance_id": row[0], "as_of": str(row[1]), "profile": row[2],
                    "capital_mwk": row[3], "status": row[4]})
    return {"item": details}


@app.get("/api/health-details")
def health_details() -> dict:
    from mse_quant.data.status import retrieval_status
    from mse_quant.ingestion.source_registry import load_sources
    from mse_quant.monitoring import health_checks as H

    with reader() as con:
        retrieval = retrieval_status(con)
        for source in retrieval.values():
            if source.get("rows") is not None:
                source["rows"] = int(source["rows"])
        return {"database": H.db_health(con), "freshness": H.data_freshness(con),
                "sources": H.scraper_health(load_sources()), "model": H.model_health(con),
                "retrieval": retrieval}


@app.get("/api/export/{dataset}")
def export_dataset(dataset: str, format: str = Query("csv", pattern="^(csv|pdf)$")):
    allowed = {
        "quotes": "SELECT * FROM raw_daily_quotes ORDER BY trade_date DESC, ticker",
        "rankings": "SELECT * FROM model_predictions ORDER BY run_date DESC, risk_rank",
        "backtests": "SELECT * FROM backtest_results ORDER BY run_ts DESC",
    }
    if dataset not in allowed:
        raise HTTPException(status_code=404, detail="Unknown export dataset")
    with reader() as con:
        frame = con.execute(allowed[dataset]).df()
    if format == "pdf":
        from mse_quant.utils.export import to_pdf_bytes
        payload = to_pdf_bytes(frame, f"MSE Quant {dataset}")
        return StreamingResponse(iter([payload]), media_type="application/pdf",
                                 headers={"Content-Disposition": f'attachment; filename="mse-{dataset}.pdf"'})
    csv = frame.to_csv(index=False)
    return StreamingResponse(iter([csv]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="mse-{dataset}.csv"'})


if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str):
    index = FRONTEND_DIST / "index.html"
    if index.exists():
        return FileResponse(index)
    raise HTTPException(status_code=404, detail="Frontend build not found")
