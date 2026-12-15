"""Official MSE mainboard (https://mse.co.mw/market/mainboard) retriever and parser.

    python -m mse_quant.ingestion.mse_mainboard --once [--db /data/mse.duckdb]
    python -m mse_quant.ingestion.mse_mainboard --backfill-dir DIR [--apply] [--db ...]   # operator only

Guarantees: robots.txt is checked first and any failure to read it blocks the fetch; explicit User-Agent;
bounded timeout; rate limit; raw HTML archived with SHA-256 before parsing; the trade date is the one the
board prints itself ("Stats as at DD/MM/YYYY"), never the clock; exactly the 17 expected counters must be
present, each with numeric open/close/volume/turnover, or nothing is written; writes are idempotent and
NULL-safe. HTTP 401/403/429/5xx are reported as "blocked" and never retried around.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
import time
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
from bs4 import BeautifulSoup

from mse_quant.data.database import connect, migrate
from mse_quant.data.merge import upsert_quotes
from mse_quant.ingestion.ingest_mse import _audit
from mse_quant.ingestion.mse_scraper import UA, robots_allows

URL = "https://mse.co.mw/market/mainboard"
SOURCE = "mse_mainboard"
SNAPSHOT_SOURCE = "mse_mainboard_snapshot"
TIMEOUT = 15
RATE_LIMIT_S = 3
# The mainboard lists exactly these 17 counters. Any other set (missing, extra, renamed) fails closed so an
# operator reviews the change instead of the pipeline guessing.
EXPECTED_SYMBOLS = frozenset({
    "AIRTEL", "BHL", "CHL", "FDHB", "FMBCH", "ICON", "ILLOVO", "MPICO", "NBM", "NBS", "NICO", "NITL", "OMU",
    "PCL", "STANDARD", "SUNBIRD", "TNM"})
_STATS_RX = re.compile(r"Stats as at\s+(\d{1,2}/\d{1,2}/\d{4})(?:\s+(\d{1,2}:\d{2}\s*[ap]m))?", re.I)
_HEADER_RX = re.compile(r"Updated on:\s*(\d{1,2}/\d{1,2}/\d{2,4})")


class BoardError(RuntimeError):
    """Board content failed validation; nothing is written."""


class BlockedError(RuntimeError):
    """The site refused or robots.txt forbids/was unreadable; never worked around."""


def _num(text: str, field: str, symbol: str) -> float:
    try:
        v = float(text.strip().replace(",", ""))
    except ValueError as e:
        raise BoardError(f"{symbol}: non-numeric {field} {text!r}") from e
    if v < 0 or v != v:
        raise BoardError(f"{symbol}: invalid {field} {v}")
    return v


def parse_mainboard(html: str | bytes) -> dict:
    """Return {trade_date, as_at, market_status, quotes, warnings}; raise BoardError when not a complete board."""
    soup = BeautifulSoup(html, "html.parser")
    text = soup.get_text(" ", strip=True)
    m = _STATS_RX.search(text)
    if not m:
        raise BoardError("board does not print its own 'Stats as at' date")
    try:
        trade_date = datetime.strptime(m.group(1), "%d/%m/%Y").date()
    except ValueError as e:
        raise BoardError(f"unreadable board date {m.group(1)!r}") from e
    if trade_date > datetime.now(UTC).date():
        raise BoardError(f"board date {trade_date} is in the future")
    warnings: list[str] = []
    h = _HEADER_RX.search(text)
    if h:
        fmt = "%d/%m/%Y" if len(h.group(1).split("/")[2]) == 4 else "%d/%m/%y"
        try:
            if datetime.strptime(h.group(1), fmt).date() != trade_date:
                warnings.append(f"header date {h.group(1)} differs from table date {trade_date}")
        except ValueError:
            warnings.append(f"unreadable header date {h.group(1)!r}")
    table = None
    for t in soup.find_all("table"):
        heads = [th.get_text(strip=True).lower() for th in t.find_all("th")]
        if heads[:1] == ["symbol"] and "close price" in heads:
            table = t
            break
    if table is None:
        raise BoardError("mainboard table not found")
    quotes, seen = [], set()
    for tr in table.find("tbody").find_all("tr") if table.find("tbody") else []:
        tds = tr.find_all("td")
        if len(tds) != 6:
            raise BoardError(f"row with {len(tds)} cells, expected 6")
        symbol = tds[0].get_text(" ", strip=True).upper()
        if symbol in seen:
            raise BoardError(f"duplicate symbol {symbol}")
        seen.add(symbol)
        o, c, _chg, vol, turn = (td.get_text(strip=True) for td in tds[1:])
        close = _num(c, "close", symbol)
        volume = _num(vol, "volume", symbol)
        if close <= 0:
            raise BoardError(f"{symbol}: close must be positive")
        if volume != int(volume):
            raise BoardError(f"{symbol}: fractional volume {volume}")
        quotes.append({"trade_date": trade_date, "ticker": symbol, "open": _num(o, "open", symbol) or None, "high": None,
                       "low": None, "close": close, "volume": int(volume), "turnover_mwk": _num(turn, "turnover", symbol)})
    if seen != EXPECTED_SYMBOLS:
        raise BoardError(f"expected exactly {len(EXPECTED_SYMBOLS)} counters; missing={sorted(EXPECTED_SYMBOLS - seen)} "
                         f"unexpected={sorted(seen - EXPECTED_SYMBOLS)}")
    ms = re.search(r"Market Status:\s*(\w+)", text)
    return {"trade_date": trade_date, "as_at": m.group(0), "market_status": ms.group(1) if ms else None,
            "quotes": quotes, "warnings": warnings}


def archive_html(content: bytes, root: Path, trade_date: date) -> tuple[Path, str]:
    sha = hashlib.sha256(content).hexdigest()
    d = root / "mainboard"
    d.mkdir(parents=True, exist_ok=True)
    path = d / f"{trade_date}_mainboard_{sha[:12]}.html"
    if not path.exists():
        path.write_bytes(content)
    return path, sha


def ingest_html(con, content: bytes, url: str, archive_root: Path, fetched_at: datetime, source: str = SOURCE) -> dict:
    sha = hashlib.sha256(content).hexdigest()
    try:
        parsed = parse_mainboard(content)
    except BoardError as e:
        _audit(con, source=source, url=url, fetched_at=fetched_at, sha256=sha, status="failed", message=f"validation failed, nothing written: {e}")
        raise
    path, sha = archive_html(content, archive_root, parsed["trade_date"])
    con.execute("BEGIN")
    try:
        upsert_quotes(con, parsed["quotes"])
        _audit(con, source=source, url=url, fetched_at=fetched_at, archive_path=str(path), sha256=sha, status="ok",
               rows=len(parsed["quotes"]),
               message=json.dumps({"trade_date": str(parsed["trade_date"]), "as_at": parsed["as_at"],
                                   "market_status": parsed["market_status"], "warnings": parsed["warnings"]}))
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise
    return {"trade_date": str(parsed["trade_date"]), "rows": len(parsed["quotes"]), "sha256": sha, "archive_path": str(path),
            "market_status": parsed["market_status"], "warnings": parsed["warnings"]}


def fetch_html(client: httpx.Client, url: str = URL, sleep=time.sleep) -> bytes:
    if not robots_allows(url, client):
        raise BlockedError(f"robots.txt disallows or could not be read: {url}")
    sleep(RATE_LIMIT_S)
    try:
        r = client.get(url, timeout=TIMEOUT)
    except httpx.HTTPError as e:
        raise RuntimeError(f"network error: {type(e).__name__}") from e
    if r.status_code in (401, 403, 429) or r.status_code >= 500:
        raise BlockedError(f"HTTP {r.status_code} from {url}; not retried or bypassed")
    r.raise_for_status()
    return r.content


def run(db_path: str, client: httpx.Client | None = None) -> dict:
    con = connect(db_path)
    migrate(con)
    fetched_at = datetime.now(UTC).replace(tzinfo=None)
    own = client is None
    client = client or httpx.Client(headers={"User-Agent": UA}, follow_redirects=True)
    try:
        try:
            content = fetch_html(client)
        except BlockedError as e:
            _audit(con, source=SOURCE, url=URL, fetched_at=fetched_at, status="blocked", message=str(e))
            raise
        except RuntimeError as e:
            _audit(con, source=SOURCE, url=URL, fetched_at=fetched_at, status="failed", message=str(e))
            raise
        return {**ingest_html(con, content, URL, Path(db_path).parent / "archive", fetched_at), "url": URL}
    finally:
        if own:
            client.close()
        con.close()


def backfill_dir(db_path: str, directory: Path, apply: bool = False) -> list[dict]:
    """Operator-invoked. Validates every mainboard-*.html (embedded date + 17 symbols); writes only with apply."""
    results = []
    con = connect(db_path) if apply else None
    if con:
        migrate(con)
    for f in sorted(directory.glob("mainboard-*.html")):
        content = f.read_bytes()
        try:
            parsed = parse_mainboard(content)
        except BoardError as e:
            results.append({"file": f.name, "status": "rejected", "reason": str(e)})
            continue
        res = {"file": f.name, "status": "valid", "trade_date": str(parsed["trade_date"]), "rows": len(parsed["quotes"])}
        if apply:
            res.update(ingest_html(con, content, f"file://{f.name}", Path(db_path).parent / "archive",
                                   datetime.now(UTC).replace(tzinfo=None), source=SNAPSHOT_SOURCE), status="written")
        results.append(res)
    if con:
        con.close()
    return results


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--backfill-dir", type=Path)
    ap.add_argument("--apply", action="store_true", help="with --backfill-dir: write; default is a dry run")
    ap.add_argument("--db", default=os.getenv("MSE_DB_PATH", "data/database/mse.duckdb"))
    a = ap.parse_args()
    try:
        if a.backfill_dir:
            print(json.dumps(backfill_dir(a.db, a.backfill_dir, a.apply), indent=1))
        elif a.once:
            print(json.dumps(run(a.db), indent=1, default=str))
        else:
            ap.error("one of --once or --backfill-dir is required")
        return 0
    except Exception as e:
        print(f"MAINBOARD INGEST FAILED: {type(e).__name__}: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
