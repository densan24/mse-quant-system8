"""Inspect MSE report archive pagination without writing any data."""
from __future__ import annotations
import json
import re
from urllib.parse import urljoin
import httpx
from mse_quant.ingestion.sessions import enumerate_daily_reports
from mse_quant.ingestion.ingest_mse import LISTING_URL, _get

def describe(html: str, label: str) -> dict:
    years = {}
    for year in (2025, 2026):
        try:
            items = enumerate_daily_reports(html, year, latest=14 if year == 2025 else None)
            years[str(year)] = {
                "count": len(items),
                "first": items[0]["published"].isoformat() if items else None,
                "last": items[-1]["published"].isoformat() if items else None,
            }
        except Exception as exc:
            years[str(year)] = {"error": f"{type(exc).__name__}: {exc}"}
    links = sorted(set(urljoin(LISTING_URL, x) for x in re.findall(r'href=["\\']([^"\\']+)["\\']', html)
                        if any(k in x.lower() for k in ("page=", "paged=", "offset=", "older", "next"))))
    return {"variant": label, "years": years, "pagination_links": links[:50]}

def main():
    variants = [
        ("base", LISTING_URL),
        ("page2", LISTING_URL + "?page=2"),
        ("page3", LISTING_URL + "?page=3"),
        ("year2025", LISTING_URL + "?year=2025"),
        ("page2_year2025", LISTING_URL + "?page=2&year=2025"),
        ("limit500", LISTING_URL + "?limit=500"),
        ("offset200", LISTING_URL + "?offset=200"),
    ]
    out = []
    with httpx.Client(follow_redirects=True, timeout=30) as client:
        for label, url in variants:
            try:
                response = _get(client, url)
                out.append({"http_status": response.status_code, **describe(response.text, label)})
            except Exception as exc:
                out.append({"variant": label, "error": f"{type(exc).__name__}: {exc}"})
    print(json.dumps(out, indent=2))

if __name__ == "__main__":
    main()
