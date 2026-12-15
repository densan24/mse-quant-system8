"""Data-state classification from what is in the database. Pure reads; nothing inferred or simulated."""
from __future__ import annotations

from datetime import date

import pandas as pd

MIN_MODEL_SESSIONS = 252   # genuine sessions required before model outputs are trusted
STALE_AFTER_DAYS = 4       # covers a weekend plus one missing day

STATE_LABELS = {
    "empty": "Empty: no quote rows in the database",
    "blocked": "Blocked: the latest retrieval was refused or failed",
    "stale": "Stale: newest session is older than expected",
    "model_insufficient": "Model gate: fewer than 252 genuine sessions",
    "ok": "Ready",
}


def quote_summary(con) -> dict:
    r = con.execute("SELECT count(*), count(DISTINCT trade_date), count(DISTINCT ticker), min(trade_date), max(trade_date) "
                    "FROM raw_daily_quotes").fetchone()
    return {"rows": r[0], "sessions": r[1], "counters": r[2],
            "earliest": str(r[3]) if r[3] else None, "latest": str(r[4]) if r[4] else None}


def retrieval_status(con) -> dict:
    """Last audit event per source (the 'last retrieval' shown to users)."""
    df = con.execute("SELECT source, url, fetched_at, extraction_status, rows_parsed, message FROM ingestion_audit_log "
                     "QUALIFY row_number() OVER (PARTITION BY source ORDER BY fetched_at DESC, id DESC) = 1 "
                     "ORDER BY fetched_at DESC").df()
    return {r.source: {"url": r.url, "fetched_at": str(r.fetched_at), "status": r.extraction_status,
                       "rows": r.rows_parsed, "message": r.message} for r in df.itertuples()}


def classify(summary: dict, retrieval: dict, today: date | None = None) -> list[str]:
    """Ordered list of state flags; ['ok'] only when none apply. Blocked/stale/insufficient can co-occur."""
    today = today or date.today()
    flags: list[str] = []
    if not summary["rows"]:
        flags.append("empty")
    live = [v for k, v in retrieval.items() if k in ("mse_mainboard", "mse_daily")]
    if live and max(live, key=lambda v: v["fetched_at"])["status"] in ("blocked", "failed"):
        flags.append("blocked")
    if summary["latest"] and (today - pd.Timestamp(summary["latest"]).date()).days > STALE_AFTER_DAYS:
        flags.append("stale")
    if summary["rows"] and summary["sessions"] < MIN_MODEL_SESSIONS:
        flags.append("model_insufficient")
    return flags or ["ok"]
