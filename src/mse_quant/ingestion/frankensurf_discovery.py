"""Optional Frankensurf-assisted discovery of MSE report links.

This only discovers candidate URLs from a configured listing page. It does not
download report bytes, parse records, mark sources verified, or ingest data.
"""
from __future__ import annotations

import re
from urllib.parse import urljoin, urlparse

from mse_quant.ingestion.source_registry import require_verified


class FrankensurfDiscoveryError(RuntimeError):
    """Raised when listing-page reading or candidate discovery fails."""


def _page_text(page: object) -> str:
    if not getattr(page, "ok", False):
        raise FrankensurfDiscoveryError(f"Frankensurf read failed: {getattr(page, 'failure', None)!r}")
    receipt = getattr(page, "receipt", None)
    quality = getattr(receipt, "quality", None) if receipt is not None else None
    if quality in {"poor", "partial"}:
        raise FrankensurfDiscoveryError(f"Listing page quality is {quality}; refusing discovery")
    text = getattr(page, "text", None)
    if not isinstance(text, str) or not text.strip():
        raise FrankensurfDiscoveryError("Frankensurf returned no listing-page text")
    return text


def _links(text: str) -> list[str]:
    markdown = re.findall(r"\[[^\]]*\]\((https?://[^)\s]+|/[^)\s]+)\)", text)
    bare = re.findall(r"https?://[^\s)\]>]+", text, flags=re.IGNORECASE)
    return list(dict.fromkeys(markdown + bare))


def discover_report_urls(
    listing_url: str,
    *,
    link_regex: str = r"(?i)\.pdf(?:\?.*)?$",
    allowed_hosts: tuple[str, ...] | None = None,
) -> list[str]:
    """Return candidate report URLs, defaulting to the listing host only."""
    try:
        import frankensurf as fs
    except ImportError as exc:
        raise FrankensurfDiscoveryError(
            "Frankensurf is optional and requires Python >=3.12; see requirements-frankensurf.txt."
        ) from exc

    text = _page_text(fs.read(listing_url))
    pattern = re.compile(link_regex)
    source_host = urlparse(listing_url).netloc.lower()
    permitted = {host.lower() for host in (allowed_hosts or (source_host,))}
    found = []
    for link in _links(text):
        absolute = urljoin(listing_url, link)
        parsed = urlparse(absolute)
        if parsed.scheme not in {"http", "https"} or parsed.netloc.lower() not in permitted:
            continue
        target = parsed.path + (("?" + parsed.query) if parsed.query else "")
        if pattern.search(target):
            found.append(absolute)
    return list(dict.fromkeys(found))


def select_report_url(source_name: str, sources: dict) -> str:
    """Choose first/last candidate per source config; require verified source."""
    source = require_verified(source_name, sources)
    listing_url = source.get("listing_url")
    if not listing_url:
        raise FrankensurfDiscoveryError(
            f"Source {source_name!r} has no listing_url; configure it after manual verification."
        )
    candidates = discover_report_urls(
        listing_url,
        link_regex=source.get("link_regex", r"(?i)\.pdf(?:\?.*)?$"),
        allowed_hosts=tuple(source.get("allowed_hosts") or (urlparse(listing_url).netloc,)),
    )
    if not candidates:
        raise FrankensurfDiscoveryError(f"No report candidates matched at {listing_url}")
    pick = source.get("pick", "first")
    if pick not in {"first", "last"}:
        raise FrankensurfDiscoveryError(f"Unsupported selection policy: {pick!r}")
    return candidates[0] if pick == "first" else candidates[-1]
