"""Single-writer daily MSE retrieval scheduler.

Runs inside the API process, sharing its service and persistent volume. Malawi
has no daylight-saving changes: 17:30 Africa/Blantyre is 15:30 UTC.
"""
from __future__ import annotations

import fcntl
import json
import logging
import os
from datetime import datetime, time
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger

LOG = logging.getLogger("mse_quant.scheduler")
TZ = ZoneInfo("Africa/Blantyre")
_scheduler: BackgroundScheduler | None = None


def _alert(payload: dict) -> None:
    """Optional operator alert; never fail ingestion because a webhook is unavailable."""
    url = os.getenv("MSE_ALERT_WEBHOOK_URL")
    if url:
        try:
            httpx.post(url, json=payload, timeout=8.0)
        except httpx.HTTPError:
            LOG.exception("Could not deliver MSE ingestion alert webhook")
    try:
        from mse_quant.monitoring.alerts import alert
        alert("MSE daily retrieval " + str(payload.get("status", "failed")), json.dumps(payload, default=str))
    except Exception:
        LOG.exception("Could not deliver configured email/Telegram alert")


def run_ingestion(db_path: str | None = None) -> dict:
    """Run HTML and PDF sources under a non-blocking cross-process lock."""
    db = db_path or os.getenv("MSE_DB_PATH", "/data/mse.duckdb")
    root = Path(db).parent
    root.mkdir(parents=True, exist_ok=True)
    lock_path = root / "mse-ingestion.lock"
    marker_path = root / "mse-ingestion-last-success.json"
    today = datetime.now(TZ).date().isoformat()
    with lock_path.open("w") as lock:
        try:
            fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            LOG.warning("Skipping scheduled ingestion: another run holds the database lock")
            return {"status": "skipped", "reason": "another ingestion is running"}
        if marker_path.exists():
            try:
                if json.loads(marker_path.read_text()).get("local_date") == today:
                    LOG.info("MSE daily retrieval already succeeded today; skipping duplicate run")
                    return {"status": "skipped", "reason": "already succeeded today"}
            except (OSError, ValueError):
                LOG.warning("Ignoring unreadable scheduler success marker")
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
            successful = "mainboard" in results or "daily_pdf" in results
            results["status"] = "ok" if successful and len(results) == 2 else ("partial" if successful else "failed")
            if successful:
                marker_path.write_text(json.dumps({"local_date": today, "completed_at": datetime.now(TZ).isoformat(),
                                                   "sources": [k for k in ("mainboard", "daily_pdf") if k in results]}))
            if results["status"] != "ok":
                _alert({"event": "mse_daily_ingestion", "status": results["status"], "local_date": today,
                        "details": results})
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


def scheduler_status() -> dict:
    """Expose the configured schedule and its next local execution time."""
    job = _scheduler.get_job("mse-daily-post-close") if _scheduler is not None else None
    next_run = job.next_run_time if job else None
    return {
        "enabled": job is not None,
        "timezone": "Africa/Blantyre",
        "schedule": "Monday-Friday at 17:30",
        "next_run": next_run.isoformat() if next_run else None,
        "max_instances": 1,
    }
