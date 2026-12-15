from __future__ import annotations

import sys
from types import SimpleNamespace

import pytest

from mse_quant.ingestion.frankensurf_discovery import (
    FrankensurfDiscoveryError,
    _links,
    _page_text,
    discover_report_urls,
)


def test_links_extract_and_deduplicate() -> None:
    text = "[daily](https://mse.co.mw/day.pdf) https://mse.co.mw/day.pdf"
    assert _links(text) == ["https://mse.co.mw/day.pdf"]


def test_page_text_rejects_failed_result() -> None:
    with pytest.raises(FrankensurfDiscoveryError, match="read failed"):
        _page_text(SimpleNamespace(ok=False, failure={"code": "HTTP_ERROR"}))


def test_page_text_rejects_partial_quality() -> None:
    page = SimpleNamespace(ok=True, receipt=SimpleNamespace(quality="partial"), text="link")
    with pytest.raises(FrankensurfDiscoveryError, match="quality is partial"):
        _page_text(page)


def test_discovery_filters_host_and_pdf(monkeypatch: pytest.MonkeyPatch) -> None:
    page = SimpleNamespace(
        ok=True,
        receipt=SimpleNamespace(quality="good"),
        text=("[report](https://mse.co.mw/day.pdf) "
              "[foreign](https://example.org/report.pdf) "
              "[page](https://mse.co.mw/day.html)"),
    )
    monkeypatch.setitem(sys.modules, "frankensurf", SimpleNamespace(read=lambda url: page))
    assert discover_report_urls("https://mse.co.mw/reports") == ["https://mse.co.mw/day.pdf"]


def test_discovery_allows_explicit_cdn_host(monkeypatch: pytest.MonkeyPatch) -> None:
    page = SimpleNamespace(
        ok=True, receipt=SimpleNamespace(quality="good"),
        text="[report](https://cdn.mse.co.mw/day.pdf)",
    )
    monkeypatch.setitem(sys.modules, "frankensurf", SimpleNamespace(read=lambda url: page))
    assert discover_report_urls(
        "https://mse.co.mw/reports", allowed_hosts=("mse.co.mw", "cdn.mse.co.mw")
    ) == ["https://cdn.mse.co.mw/day.pdf"]
