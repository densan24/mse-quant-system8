"""Retest the failed official MSE PDFs and validate the 14 latest 2025 sessions."""
from __future__ import annotations
import json
import sys
from datetime import UTC, date, datetime
import httpx
from mse_quant.ingestion.sessions import enumerate_daily_reports, _validate
from mse_quant.ingestion.ingest_mse import LISTING_URL, _get
from mse_quant.ingestion.mse_scraper import UA

STATUS_URL = "https://mse-quant-dashboard-production.up.railway.app/api/backfill-status?year=2026"

def validate_items(client, items, label):
    good, failed = [], []
    total = len(items)
    for i, item in enumerate(items, 1):
        try:
            expected = item["published"] if "published" in item else date.fromisoformat(item["date"])
            pdf = _get(client, item["url"]).content
            parsed = _validate(pdf, expected)
            good.append({"date": expected.isoformat(), "url": item["url"],
                         "quotes": len(parsed["quotes"]), "indices": len(parsed["index"])})
        except Exception as exc:
            failed.append({"date": str(item.get("date") or item.get("published")),
                           "url": item["url"], "error": f"{type(exc).__name__}: {exc}"})
        if i % 10 == 0 or i == total:
            print(f"{label}: checked {i}/{total}; validated {len(good)}; failed {len(failed)}", flush=True)
    return {"checked": total, "validated": len(good), "failed": failed, "validated_sessions": good}

def main():
    with httpx.Client(headers={"User-Agent": UA}, follow_redirects=True, timeout=30) as client:
        status_response = client.get(STATUS_URL)
        status_response.raise_for_status()
        status = status_response.json()
        failed_2026 = status.get("failed_sessions", [])
        retest_2026 = validate_items(client, failed_2026, "2026 failed reports")

        html = _get(client, LISTING_URL).text
        try:
            recent_2025 = enumerate_daily_reports(html, 2025, latest=14)
            retest_2025 = validate_items(client, recent_2025, "2025 recent reports")
            archive_error = None
        except Exception as exc:
            retest_2025 = {"checked": 0, "validated": 0, "failed": []}
            archive_error = f"{type(exc).__name__}: {exc}"

    result = {
        "generated_at": datetime.now(UTC).isoformat(),
        "backfill_snapshot": {
            "status": status.get("status"),
            "candidate_sessions": status.get("candidate_sessions"),
            "processed_sessions": status.get("processed_sessions"),
            "written_count": status.get("written_count"),
            "failed_count": status.get("failed_count"),
            "updated_at": status.get("updated_at"),
        },
        "2026_failed_pdf_retest": retest_2026,
        "2025_recent_14": retest_2025,
        "2025_archive_error": archive_error,
    }
    print(json.dumps(result, indent=2))
    if retest_2026["failed"] or retest_2025["failed"] or retest_2025["checked"] < 14 or archive_error:
        return 1
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
