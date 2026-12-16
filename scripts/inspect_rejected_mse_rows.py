"""Read-only inspection of the three MSE PDFs that failed strict validation."""
from __future__ import annotations
import json
import tempfile
from datetime import date, datetime, UTC
from pathlib import Path
import httpx
from mse_quant.ingestion import mse_pdf_parser as P
from mse_quant.ingestion.ingest_mse import _get
from mse_quant.ingestion.mse_scraper import UA

TARGETS = [
    {"date": "2026-03-12", "url": "https://mse.co.mw/market/reports/5019"},
    {"date": "2026-03-30", "url": "https://mse.co.mw/market/reports/5036"},
    {"date": "2025-12-19", "url": "https://mse.co.mw/market/reports/4936"},
]

def inspect(client, item):
    response = _get(client, item["url"])
    pdf = response.content
    if not pdf.startswith(b"%PDF"):
        raise ValueError("MSE response is not a PDF")
    with tempfile.NamedTemporaryFile(suffix=".pdf") as tmp:
        tmp.write(pdf)
        tmp.flush()
        parsed = P.parse_report(P.extract_lines(tmp.name))
    return {
        "expected_date": item["date"],
        "parsed_date": parsed["trade_date"].isoformat(),
        "url": item["url"],
        "checks": parsed["checks"],
        "rejected_rows": parsed["rejected"],
        "accepted_tickers": [row["ticker"] for row in parsed["quotes"]],
        "pdf_bytes": len(pdf),
    }

def main():
    results = []
    with httpx.Client(headers={"User-Agent": UA}, follow_redirects=True, timeout=30) as client:
        for item in TARGETS:
            try:
                results.append(inspect(client, item))
            except Exception as exc:
                results.append({"expected_date": item["date"], "url": item["url"],
                                "error": f"{type(exc).__name__}: {exc}"})
    print(json.dumps({"generated_at": datetime.now(UTC).isoformat(), "reports": results}, indent=2))
    return 0 if all("rejected_rows" in x for x in results) else 1

if __name__ == "__main__":
    raise SystemExit(main())
