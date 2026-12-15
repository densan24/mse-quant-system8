"""Fetch the newest official MSE daily report, parse it, archive it and idempotently write DuckDB.

    python -m mse_quant.ingestion.ingest_mse --once [--db /data/mse.duckdb]

Only values present in the report are stored. Source date comes from report content.
Network timeouts are <= 15 s, robots.txt is honoured, requests are rate limited.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import UTC, datetime
from html import unescape
from pathlib import Path

import httpx

from mse_quant.data.database import connect, migrate
from mse_quant.ingestion import mse_pdf_parser as P
from mse_quant.ingestion.mse_scraper import UA, robots_allows

LISTING_URL = "https://mse.co.mw/market/reports"
SOURCE = "mse_daily"
TIMEOUT = 15
ROW_RX = re.compile(r"<tr>\s*<td><span>(?P<title>[^<]*)</span></td>\s*<td>(?P<type>[^<]*)</td>\s*<td>(?P<pub>[^<]*)</td>\s*<td><a[^>]*href=\"(?P<url>[^\"]+)\"", re.S)


def latest_daily_report(listing_html: str) -> dict:
    best = None
    for m in ROW_RX.finditer(listing_html):
        if m["type"].strip() != "Daily Reports":
            continue
        try:
            pub = datetime.strptime(unescape(m["pub"]).strip(), "%d %B %Y").date()
        except ValueError:
            continue
        if best is None or pub > best["published"]:
            best = {"title": m["title"].strip(), "published": pub, "url": m["url"]}
    if not best:
        raise RuntimeError("no 'Daily Reports' rows found in listing")
    return best


def _get(client: httpx.Client, url: str) -> httpx.Response:
    if not robots_allows(url, client):
        raise PermissionError(f"robots.txt disallows or unreachable: {url}")
    time.sleep(3)
    r = client.get(url, timeout=TIMEOUT)
    r.raise_for_status()
    return r


def _audit(con, **a) -> None:
    con.execute("DELETE FROM ingestion_audit_log WHERE source=? AND sha256=?", [a["source"], a["sha256"]]) if a.get("sha256") else None
    nid = con.execute("SELECT coalesce(max(id),0)+1 FROM ingestion_audit_log").fetchone()[0]
    con.execute(
        "INSERT INTO ingestion_audit_log(id,source,url,fetched_at,archive_path,sha256,extraction_status,rows_parsed,message) VALUES (?,?,?,?,?,?,?,?,?)",
        [nid, a["source"], a["url"], a["fetched_at"], a.get("archive_path"), a.get("sha256"), a["status"], a.get("rows", 0), a["message"]],
    )


def write_report(con, parsed: dict) -> dict:
    """Idempotent upsert of quotes and index rows. Returns counters."""
    for q in parsed["quotes"]:
        con.execute(
            "INSERT OR REPLACE INTO raw_daily_quotes(trade_date,ticker,open,high,low,close,volume) VALUES (?,?,?,?,?,?,?)",
            [q["trade_date"], q["ticker"], q["open"], q["high"], q["low"], q["close"], q["volume"]],
        )
    for r in parsed["index"]:
        sql = "INSERT OR REPLACE" if r["is_report_date"] else "INSERT OR IGNORE"  # prior-day values never overwrite that day's own report
        con.execute(f"{sql} INTO masi_index(index_date,masi,dsi,fsi) VALUES (?,?,?,?)", [r["index_date"], r["masi"], r["dsi"], r["fsi"]])
    return {"quotes": len(parsed["quotes"]), "index": len(parsed["index"])}


def ingest_pdf(con, pdf_bytes: bytes, url: str, archive_root: Path, fetched_at: datetime) -> dict:
    sha = hashlib.sha256(pdf_bytes).hexdigest()
    if not pdf_bytes.startswith(b"%PDF"):
        _audit(con, source=SOURCE, url=url, fetched_at=fetched_at, sha256=sha, status="failed", message="response is not a PDF")
        raise RuntimeError("response is not a PDF")
    tmp = archive_root / f"_{sha}.pdf"
    archive_root.mkdir(parents=True, exist_ok=True)
    tmp.write_bytes(pdf_bytes)
    try:
        parsed = P.parse_report(P.extract_lines(tmp))
    except Exception as e:
        tmp.unlink(missing_ok=True)
        _audit(con, source=SOURCE, url=url, fetched_at=fetched_at, sha256=sha, status="failed", message=f"parse error: {e}")
        raise
    path = archive_root / f"{parsed['trade_date']}_mse_daily_{sha[:12]}.pdf"
    tmp.replace(path)
    c = parsed["checks"]
    ok = c["volume_matches_report_total"] and c["index_date_matches_report"] and bool(parsed["quotes"]) and bool(parsed["index"])
    summary = {"checks": c, "snapshot": parsed["snapshot"], "rejected": parsed["rejected"][:20]}
    if not ok:
        _audit(con, source=SOURCE, url=url, fetched_at=fetched_at, archive_path=str(path), sha256=sha, status="failed", rows=0,
               message="validation failed, nothing written: " + json.dumps(summary, default=str))
        raise RuntimeError(f"validation failed: {c}")
    con.execute("BEGIN")
    try:
        counts = write_report(con, parsed)
        _audit(con, source=SOURCE, url=url, fetched_at=fetched_at, archive_path=str(path), sha256=sha, status="ok", rows=counts["quotes"],
               message=f"trade_date={parsed['trade_date']} index_rows={counts['index']} " + json.dumps(summary, default=str))
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return {"trade_date": str(parsed["trade_date"]), "sha256": sha, "archive_path": str(path), **counts}


def run(db_path: str) -> dict:
    con = connect(db_path)
    migrate(con)
    fetched_at = datetime.now(UTC).replace(tzinfo=None)
    with httpx.Client(headers={"User-Agent": UA}, follow_redirects=True) as client:
        listing = latest_daily_report(_get(client, LISTING_URL).text)
        pdf = _get(client, listing["url"]).content
    result = ingest_pdf(con, pdf, listing["url"], Path(db_path).parent / "archive", fetched_at)
    con.close()
    return {**result, "url": listing["url"], "listing_title": listing["title"]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true", required=True)
    ap.add_argument("--db", default=os.getenv("MSE_DB_PATH", "data/database/mse.duckdb"))
    a = ap.parse_args()
    try:
        print(json.dumps(run(a.db), indent=1))
        return 0
    except Exception as e:  # bounded, reported, non-synthetic
        print(f"INGEST FAILED: {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
