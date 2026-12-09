from __future__ import annotations

import pandas as pd


def db_health(con) -> dict:
    try:
        con.execute("SELECT 1").fetchone()
        v = con.execute("SELECT max(version) FROM schema_migrations").fetchone()[0]
        return {"ok": v is not None, "schema_version": v}
    except Exception as e:
        return {"ok": False, "error": type(e).__name__}

def data_freshness(con, max_age_days: int = 5) -> dict:
    d = con.execute("SELECT max(trade_date) FROM raw_daily_quotes").fetchone()[0]
    if d is None:
        return {"ok": False, "latest": None, "reason": "no quotes in database"}
    age = (pd.Timestamp.today().normalize() - pd.Timestamp(d)).days
    return {"ok": age <= max_age_days, "latest": str(d), "age_days": age}

def scraper_health(sources: dict) -> dict:
    return {k: {"ok": v.get("status") == "verified" and bool(v.get("listing_url")), "status": v.get("status")} for k, v in sources.items()}

def model_health(con, max_age_days: int = 45) -> dict:
    r = con.execute("SELECT model_run_id, run_ts, status FROM model_runs ORDER BY run_ts DESC LIMIT 1").fetchone()
    if not r:
        return {"ok": False, "reason": "no model run recorded"}
    age = (pd.Timestamp.now() - pd.Timestamp(r[1])).days
    return {"ok": r[2] == "ok" and age <= max_age_days, "run_id": r[0], "age_days": age, "status": r[2]}
