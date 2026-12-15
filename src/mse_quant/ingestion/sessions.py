"""Historical import of every daily report listed by the official MSE archive.

Dry-run is the default. Apply with:
  python -m mse_quant.ingestion.sessions --year 2026 --apply --db /data/mse.duckdb

Each PDF is independently date-checked against its listing row, parsed with the
same production parser, archived by SHA-256 and committed idempotently.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import UTC, date, datetime
from html import unescape
from pathlib import Path
from urllib.parse import urljoin

import httpx

from mse_quant.data.database import connect, migrate
from mse_quant.ingestion.ingest_mse import LISTING_URL, ROW_RX, _get, ingest_pdf
from mse_quant.ingestion import mse_pdf_parser as P
from mse_quant.ingestion.mse_scraper import UA

PARSER_VERSION = "mse-pdf-2"
DEFAULT_YEAR = 2026


def enumerate_daily_reports(html: str, year: int) -> list[dict]:
    """Return actual daily report rows for year, sorted by date; no weekday inference."""
    found: dict[date, dict] = {}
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
        if published in found and found[published]["url"] != url:
            raise ValueError(f"duplicate daily reports for {published}: {found[published]['url']} and {url}")
        found[published] = item
    return [found[d] for d in sorted(found)]


def _validate(pdf: bytes, expected: date) -> dict:
    if not pdf.startswith(b"%PDF"):
        raise ValueError("MSE report response is not a PDF")
    import tempfile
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


def run(year: int, db_path: str, apply: bool, limit: int | None = None) -> dict:
    fetched_at = datetime.now(UTC).replace(tzinfo=None)
    archive = Path(db_path).parent / "archive"
    con = connect(db_path)
    migrate(con)
    report = {"year": year, "mode": "apply" if apply else "dry-run", "listing_url": LISTING_URL,
              "listing_fetched_at": fetched_at.isoformat(), "parser_version": PARSER_VERSION,
              "candidate_sessions": 0, "validated_sessions": [], "failed_sessions": [], "written_sessions": []}
    try:
        with httpx.Client(headers={"User-Agent": UA}, follow_redirects=True) as client:
            listing = _get(client, LISTING_URL).text
            sessions = enumerate_daily_reports(listing, year)
            report["candidate_sessions"] = len(sessions)
            if limit:
                sessions = sessions[:limit]
            for item in sessions:
                try:
                    response = _get(client, item["url"])
                    session_fetched_at = datetime.now(UTC).replace(tzinfo=None)
                    parsed = _validate(response.content, item["published"])
                    report["validated_sessions"].append({
                        "date": item["published"].isoformat(), "title": item["title"], "url": item["url"],
                        "quote_rows": len(parsed["quotes"]), "index_rows": len(parsed["index"]),
                        "sha256": __import__("hashlib").sha256(response.content).hexdigest(),
                    })
                    if apply:
                        result = ingest_pdf(con, response.content, item["url"], archive / "pdf", session_fetched_at)
                        report["written_sessions"].append(result)
                except Exception as exc:
                    report["failed_sessions"].append({"date": item["published"].isoformat(),
                                                       "url": item["url"], "error": f"{type(exc).__name__}: {exc}"})
    finally:
        con.close()
    report["validated_count"] = len(report["validated_sessions"])
    report["written_count"] = len(report["written_sessions"])
    report["failed_count"] = len(report["failed_sessions"])
    report["complete"] = report["candidate_sessions"] > 0 and report["failed_count"] == 0 and (
        not apply or report["written_count"] == report["candidate_sessions"])
    return report


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate/import dated official MSE daily reports.")
    parser.add_argument("--year", type=int, default=DEFAULT_YEAR)
    parser.add_argument("--db", default=os.getenv("MSE_DB_PATH", "data/database/mse.duckdb"))
    parser.add_argument("--apply", action="store_true", help="write validated sessions; dry-run is default")
    parser.add_argument("--limit", type=int, help="limit number of sessions (testing only)")
    args = parser.parse_args()
    result = run(args.year, args.db, args.apply, args.limit)
    print(json.dumps(result, indent=2, default=str))
    return 0 if result["failed_count"] == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
