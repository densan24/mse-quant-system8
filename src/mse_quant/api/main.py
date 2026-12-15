"""Production API for the MSE Quant React application.

All market values come from the persistent DuckDB database. No demo or synthetic
observations are served by this API.
"""
from __future__ import annotations

import json
import os
import threading
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Iterator

import duckdb
from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from mse_quant.data.database import connect, migrate
from mse_quant.data.status import MIN_MODEL_SESSIONS, quote_summary, retrieval_status
from mse_quant.ingestion.scheduler import start_scheduler, stop_scheduler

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
    """Opt-in one-shot historical import, enabled only by a Railway environment variable."""
    global _backfill_thread
    if os.getenv("MSE_BACKFILL_2026_ON_START") != "1":
        return
    marker = DB_PATH.parent / "mse-2026-backfill-complete.json"
    if marker.exists():
        return

    def worker() -> None:
        try:
            from mse_quant.ingestion.sessions import run
            result = run(2026, str(DB_PATH), apply=True)
            if result.get("complete"):
                marker.write_text(json.dumps({"complete": True, "completed_at": result.get("updated_at"),
                                              "candidate_sessions": result.get("candidate_sessions"),
                                              "written_sessions": result.get("written_count")}))
        except Exception:
            import logging
            logging.getLogger("mse_quant.backfill").exception("2026 MSE historical backfill failed")

    _backfill_thread = threading.Thread(target=worker, name="mse-2026-backfill", daemon=True)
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
                "quote_rows": con.execute("SELECT count(*) FROM raw_daily_quotes").fetchone()[0]}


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


if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")


@app.get("/{path:path}", include_in_schema=False)
def frontend(path: str):
    index = FRONTEND_DIST / "index.html"
    if index.exists():
        return FileResponse(index)
    raise HTTPException(status_code=404, detail="Frontend build not found")
