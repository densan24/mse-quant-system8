"""Read-only live diagnostic of MSE daily PDFs; never writes to a database."""
from __future__ import annotations
import json
import sys
from datetime import UTC, datetime
import httpx
from mse_quant.ingestion.sessions import enumerate_daily_reports, _validate
from mse_quant.ingestion.ingest_mse import LISTING_URL, _get
from mse_quant.ingestion.mse_scraper import UA

def inspect_year(client, html, year, take_last=None):
    reports = enumerate_daily_reports(html, year)
    selected = reports[-take_last:] if take_last else reports
    good, failed = [], []
    for item in selected:
        try:
            pdf = _get(client, item["url"]).content
            parsed = _validate(pdf, item["published"])
            good.append({"date": item["published"].isoformat(), "url": item["url"],
                         "quotes": len(parsed["quotes"]), "indices": len(parsed["index"])})
        except Exception as exc:
            failed.append({"date": item["published"].isoformat(), "url": item["url"],
                           "error": f"{type(exc).__name__}: {exc}"})
    return {"year": year, "archive_candidates": len(reports), "checked": len(selected),
            "validated": len(good), "failed": failed, "validated_sessions": good}

def main():
    with httpx.Client(headers={"User-Agent": UA}, follow_redirects=True, timeout=30) as client:
        html = _get(client, LISTING_URL).text
        result = {
            "generated_at": datetime.now(UTC).isoformat(),
            "2026": inspect_year(client, html, 2026),
            "2025_recent": inspect_year(client, html, 2025, take_last=14),
        }
    print(json.dumps(result, indent=2))
    if result["2026"]["failed"] or result["2025_recent"]["failed"]:
        return 1
    if result["2025_recent"]["checked"] < 14:
        print("WARNING: archive exposed fewer than 14 2025 sessions", file=sys.stderr)
        return 2
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
