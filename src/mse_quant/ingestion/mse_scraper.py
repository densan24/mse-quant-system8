"""HTTP retrieval with robots.txt respect, rate limiting, retries and checksummed archiving.
UNVERIFIED against live MSE/RBM hosts (blocked in build sandbox)."""
from __future__ import annotations

import hashlib
import time
import urllib.robotparser
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

import httpx

UA = "mse-quant-research/0.1 (contact: set-in-config)"
_last: dict[str, float] = {}

def robots_allows(url: str, client: httpx.Client) -> bool:
    p = urlparse(url)
    rp = urllib.robotparser.RobotFileParser()
    try:
        r = client.get(f"{p.scheme}://{p.netloc}/robots.txt", timeout=10)
        if r.status_code in (401, 403, 429) or r.status_code >= 500:
            return False  # fail closed: robots.txt unreadable or access refused
        rp.parse(r.text.splitlines() if r.status_code == 200 else [])  # 404 = no rules
    except httpx.HTTPError:
        return False  # fail closed
    return rp.can_fetch(UA, url)

def fetch(url: str, client: httpx.Client | None = None, rate_limit_s: float = 3.0, retries: int = 3, timeout: float = 30) -> bytes:
    own = client is None
    client = client or httpx.Client(headers={"User-Agent": UA}, follow_redirects=True)
    try:
        if not robots_allows(url, client):
            raise PermissionError(f"robots.txt disallows or unreachable: {url}")
        host = urlparse(url).netloc
        for i in range(retries):
            wait = rate_limit_s - (time.time() - _last.get(host, 0))
            if wait > 0:
                time.sleep(wait)
            _last[host] = time.time()
            try:
                r = client.get(url, timeout=timeout)
                r.raise_for_status()
                return r.content
            except httpx.HTTPError:
                if i == retries - 1:
                    raise
                time.sleep(2 ** i)
        raise RuntimeError("unreachable")
    finally:
        if own:
            client.close()

def archive(content: bytes, trade_date: str, suffix: str = "mse.pdf", root: str | Path = "data/archive") -> dict:
    """Save as YYYY-MM-DD_mse.pdf; return audit metadata (url/status filled by caller)."""
    Path(root).mkdir(parents=True, exist_ok=True)
    path = Path(root) / f"{trade_date}_{suffix}"
    path.write_bytes(content)
    return {"archive_path": str(path), "sha256": hashlib.sha256(content).hexdigest(),
            "fetched_at": datetime.now(UTC).isoformat()}
