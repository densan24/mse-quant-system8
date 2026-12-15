"""Single-writer daily MSE retrieval scheduler.

Runs inside the API process so the API and writer share one service/volume.
A process lock prevents overlapping jobs or duplicate execution after restarts.
"""
from __future__ import annotations

import fcntl
import logging
import os
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

LOG = logging.getLogger("mse_quant.scheduler")
TZ = ZoneInfo("Africa/Blantyre")
_scheduler: BackgroundScheduler | None = None


def run_ingestion(db_path: str | None = None) -> dict:
    """Run the HTML and PDF sources under one non-blocking cross-process lock."""
    db = db_path or os.getenv("MSE_DB_PATH", "/data/mse.duckdb")
    lock_path = Path(db).parent / "mse-ingestion.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("w") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            LOG.warning("Skipping scheduled ingestion: another run holds the database lock")
            return {"status": "skipped", "reason": "another ingestion is running"}
        results: dict[str, object] = {}
        try:
            from mse_quant.ingestion.mse_mainboard import run as run_mainboard
            from mse_quant.ingestion.ingest_mse import run as run_pdf

            try:
                results["mainboard"] = run_mainboard(db)
            except Exception as exc:
                results["mainboard_error"] = f"{type(exc).__name__}: {exc}"
                LOG.exception("MSE mainboard retrieval failed")
            try:
                results["daily_pdf"] = run_pdf(db)
            except Exception as exc:
                results["daily_pdf_error"] = f"{type(exc).__name__}: {exc}"
                LOG.exception("MSE daily PDF retrieval failed")
            results["status"] = "ok" if "mainboard" in results or "daily_pdf" in results else "failed"
            return results
        finally:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)


def _startup_catchup(db_path: str) -> None:
    now = datetime.now(TZ)
    if now.weekday() < 5 and now.time() >= time(17, 30):
        LOG.info("Post-close startup catch-up: local time is %s", now.isoformat())
        run_ingestion(db_path)


def start_scheduler(db_path: str) -> None:
    global _scheduler
    if _scheduler is not None:
        return
    scheduler = BackgroundScheduler(timezone=TZ, daemon=True)
    scheduler.add_job(
        run_ingestion,
        CronTrigger(day_of_week="mon-fri", hour=17, minute=30, timezone=TZ),
        args=[db_path],
        id="mse-daily-post-close",
        replace_existing=True,
        coalesce=True,
        max_instances=1,
        misfire_grace_time=3600,
    )
    scheduler.start()
    _scheduler = scheduler
    LOG.info("Daily MSE retrieval scheduled for 17:30 Africa/Blantyre, Monday-Friday")
    _startup_catchup(db_path)


def stop_scheduler() -> None:
    global _scheduler
    if _scheduler is not None:
        _scheduler.shutdown(wait=False)
        _scheduler = None
