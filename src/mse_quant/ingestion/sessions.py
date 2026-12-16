"""Historical import of every daily report listed by the official MSE archive.

Dry-run is the default. Apply with:
  python -m mse_quant.ingestion.sessions --year 2026 --apply --db /data/mse.duckdb

Each PDF is independently date-checked against its listing row, parsed with the
production parser, archived by SHA-256 and committed idempotently. Progress is
written to the persistent DB directory after each report.
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import sys
import tempfile
from datetime import UTC, date, datetime
from html import unescape
from pathlib import Path
from urllib.parse import urljoin

import httpx

from mse_quant.data.database import connect, migrate
from mse_quant.ingestion.ingest_mse import LISTING_URL, ROW_RX, _get, ingest_pdf
from mse_quant.ingestion import mse_pdf_parser as P
from mse_quant.ingestion.mse_scraper import UA

PARSER_VERSION = "mse-pdf-3"


def enumerate_daily_reports(html: str, year: int, latest: int | None = None) -> list[dict]:
    """Return actual daily report rows for year, sorted by date; no weekday inference.

    When selecting a recent window, duplicate dates outside that window are ignored;
    conflicting reports inside the selected window still fail closed.
    """
    found: dict[date, list[dict]] = {}
    for match in ROW_RX.finditer(html):
        if match["type"].strip() != "Daily Reports":
            continue
        title = unescape(match["title"]).strip()
        try:
            published = datetime.strptime(unescape(match["pub"]).strip(), "%d %B %Y").date()
        except ValueError:
            continue
        if published.year != year or not title.lower().startswith("daily"):
            continue
        url = urljoin(LISTING_URL, unescape(match["url"]).strip())
        item = {"title": title, "published": published, "url": url}
        found.setdefault(published, []).append(item)

    dates = sorted(found)
    if latest is not None:
        if latest < 1:
            raise ValueError("latest must be at least 1")
        dates = dates[-latest:]

    selected = []
    for published in dates:
        unique = {item["url"]: item for item in found[published]}
        if len(unique) > 1:
            urls = sorted(unique)
            raise ValueError(f"duplicate daily reports for {published}: {' and '.join(urls)}")
        selected.append(next(iter(unique.values())))
    return selected


def _validate(pdf: bytes, expected: date) -> dict:
    if not pdf.startswith(b"%PDF"):
        raise ValueError("MSE report response is not a PDF")
    with tempfile.NamedTemporaryFile(suffix=".pdf") as tmp:
        tmp.write(pdf)
        tmp.flush()
        parsed = P.parse_report(P.extract_lines(tmp.name))
    if parsed["trade_date"] != expected:
        raise ValueError(f"listing date {expected} does not match PDF date {parsed['trade_date']}")
    checks = parsed["checks"]
    if not checks.get("volume_matches_report_total") or not checks.get("index_date_matches_report"):
        raise ValueError(f"PDF validation checks failed: {checks}")
    if not parsed["quotes"] or not parsed["index"]:
        raise ValueError("PDF is missing equity quotes or index observations")
    if parsed["rejected"]:
        raise ValueError(f"PDF has rejected equity rows: {parsed['rejected'][:5]}")
    return parsed


def _save_status(path: Path, report: dict) -> None:
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(report, indent=2, default=str))
    tmp.replace(path)


def run(year: int, db_path: str, apply: bool, limit: int | None = None, latest: int | None = None) -> dict:
    fetched_at = datetime.now(UTC).replace(tzinfo=None)
    db_dir = Path(db_path).parent
    db_dir.mkdir(parents=True, exist_ok=True)
    status_path = db_dir / f"mse-{year}-backfill-status.json"
    lock = None
    if apply:
        lock = (db_dir / "mse-ingestion.lock").open("w")
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX)
    con = connect(db_path) if apply else None
    report = {"year": year, "mode": "apply" if apply else "dry-run", "status": "running",
              "listing_url": LISTING_URL, "listing_fetched_at": fetched_at.isoformat(),
              "parser_version": PARSER_VERSION, "candidate_sessions": 0, "processed_sessions": 0,
              "validated_sessions": [], "failed_sessions": [], "written_sessions": []}
    try:
        if con:
            migrate(con)
        _save_status(status_path, report)
        with httpx.Client(headers={"User-Agent": UA}, follow_redirects=True) as client:
            listing = _get(client, LISTING_URL).text
            if limit is not None and latest is not None:
                raise ValueError("use either --limit or --latest, not both")
            sessions = enumerate_daily_reports(listing, year, latest=latest)
            report["candidate_sessions"] = len(sessions)
            if limit is not None:
                sessions = sessions[:limit]
            _save_status(status_path, report)
            for item in sessions:
                try:
                    response = _get(client, item["url"])
                    parsed = _validate(response.content, item["published"])
                    digest = __import__("hashlib").sha256(response.content).hexdigest()
                    report["validated_sessions"].append({
                        "date": item["published"].isoformat(), "title": item["title"], "url": item["url"],
                        "quote_rows": len(parsed["quotes"]), "index_rows": len(parsed["index"]), "sha256": digest,
                    })
                    if apply and con:
                        session_fetched_at = datetime.now(UTC).replace(tzinfo=None)
                        result = ingest_pdf(con, response.content, item["url"], db_dir / "archive" / "pdf",
                                            session_fetched_at)
                        report["written_sessions"].append(result)
                except Exception as exc:
                    report["failed_sessions"].append({"date": item["published"].isoformat(),
                                                       "url": item["url"], "error": f"{type(exc).__name__}: {exc}"})
                report["processed_sessions"] += 1
                report["updated_at"] = datetime.now(UTC).isoformat()
                _save_status(status_path, report)
    except Exception as exc:
        report["status"] = "failed"
        report["fatal_error"] = f"{type(exc).__name__}: {exc}"
        report["updated_at"] = datetime.now(UTC).isoformat()
        _save_status(status_path, report)
        raise
    finally:
        if con:
            con.close()
        if lock:
            fcntl.flock(lock.fileno(), fcntl.LOCK_UN)
            lock.close()
    report["validated_count"] = len(report["validated_sessions"])
    report["written_count"] = len(report["written_sessions"])
    report["failed_count"] = len(report["failed_sessions"])
    report["complete"] = report["candidate_sessions"] > 0 and report["failed_count"] == 0 and (
        not apply or report["written_count"] == report["candidate_sessions"])
    report["status"] = "complete" if report["complete"] else ("partial" if report["validated_count"] else "failed")
    report["updated_at"] = datetime.now(UTC).isoformat()
    _save_status(status_path, report)
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate/import dated official MSE daily reports.")
    parser.add_argument("--year", type=int, default=2026)
    parser.add_argument("--db", default=os.getenv("MSE_DB_PATH", "data/database/mse.duckdb"))
    parser.add_argument("--apply", action="store_true", help="write validated sessions; dry-run is default")
    parser.add_argument("--limit", type=int, help="limit number of oldest sessions (testing only)")
    parser.add_argument("--latest", type=int, help="select the latest N actual report dates")
    args = parser.parse_args()
    result = run(args.year, args.db, args.apply, args.limit, args.latest)
    print(json.dumps(result, indent=2, default=str))
    return 0 if result["failed_count"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
