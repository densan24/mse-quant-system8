"""Mainboard parser/retriever tests. The HTML is a synthetic page with the same structure as the official board."""
import hashlib
from datetime import UTC, date, datetime
from pathlib import Path

import httpx
import pytest

from mse_quant.data.database import connect, migrate
from mse_quant.data.merge import upsert_index, upsert_quotes
from mse_quant.data.status import classify, quote_summary, retrieval_status
from mse_quant.ingestion import mse_mainboard as M

SYMS = sorted(M.EXPECTED_SYMBOLS)


def board(date_text="14/12/2026", symbols=SYMS, header="14/12/26", bad=None):
    rows = "".join(
        f'<tr><td><i class="fa fa-sort">&nbsp;</i><a href="x"> {s}</a></td><td class="text-right">10.00</td>'
        f'<td class="text-right">{bad or "11.50"}</td><td class="text-right">0</td><td class="text-right">1,000.00</td>'
        f'<td class="text-right">11,500.00</td></tr>' for s in symbols)
    return (f'<html><small>Updated on:&nbsp;<span>{header} 14:45pm</span></small>Market Status: <span>Open</span>'
            '<table><thead><tr><th>Symbol</th><th>Open Price</th><th>Close Price</th><th>% Change</th><th>Volume</th>'
            f'<th>Turnover (MK)</th></tr></thead><tbody>{rows}</tbody><tfoot><tr><td colspan="6"><i>Stats as at {date_text} 14:45pm</i>'
            '</td></tr></tfoot></table></html>').encode()


@pytest.fixture
def con():
    c = connect(":memory:")
    migrate(c)
    return c


def test_parse_reads_board_date_and_17_counters():
    r = M.parse_mainboard(board())
    assert r["trade_date"] == date(2026, 12, 14) and len(r["quotes"]) == 17 and r["market_status"] == "Open"
    q = r["quotes"][0]
    assert q["close"] == 11.5 and q["volume"] == 1000 and q["turnover_mwk"] == 11500.0 and q["high"] is None


def test_date_is_the_boards_not_the_clock():
    assert M.parse_mainboard(board("11/12/2026", header="11/12/26"))["trade_date"] == date(2026, 12, 11)


def test_header_mismatch_is_warning_only():
    assert M.parse_mainboard(board(header="10/12/26"))["warnings"]


@pytest.mark.parametrize("html", [board(symbols=SYMS[:-1]), board(symbols=SYMS + ["EXTRA"]), board(symbols=SYMS[:-1] + ["ZZZ"]),
                                  board(symbols=SYMS + [SYMS[0]]), board(bad="n/a"), board(date_text="31/02/2026"),
                                  board(date_text="14/12/2099"), b"<html>nothing</html>"])
def test_incomplete_or_invalid_board_rejected(html):
    with pytest.raises(M.BoardError):
        M.parse_mainboard(html)


def test_missing_date_rejected():
    with pytest.raises(M.BoardError):
        M.parse_mainboard(board().replace(b"Stats as at", b"Stats"))


def test_ingest_archives_audits_and_is_idempotent(con, tmp_path):
    html = board()
    now = datetime.now(UTC).replace(tzinfo=None)
    for _ in range(2):
        res = M.ingest_html(con, html, M.URL, tmp_path, now)
    assert res["sha256"] == hashlib.sha256(html).hexdigest()
    assert Path(res["archive_path"]).read_bytes() == html
    assert con.execute("SELECT count(*) FROM raw_daily_quotes").fetchone()[0] == 17
    assert con.execute("SELECT count(*), min(url) FROM ingestion_audit_log WHERE extraction_status='ok'").fetchone() == (1, M.URL)


def test_invalid_board_writes_nothing_and_audits_failure(con, tmp_path):
    with pytest.raises(M.BoardError):
        M.ingest_html(con, board(symbols=SYMS[:5]), M.URL, tmp_path, datetime.now(UTC).replace(tzinfo=None))
    assert con.execute("SELECT count(*) FROM raw_daily_quotes").fetchone()[0] == 0
    assert con.execute("SELECT extraction_status FROM ingestion_audit_log").fetchone()[0] == "failed"
    assert not list(tmp_path.rglob("*.html"))


def _client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler), headers={"User-Agent": M.UA})


def test_robots_disallow_blocks_fetch():
    c = _client(lambda r: httpx.Response(200, text="User-agent: *\nDisallow: /market/") if r.url.path == "/robots.txt" else httpx.Response(200, content=board()))
    with pytest.raises(M.BlockedError):
        M.fetch_html(c, sleep=lambda s: None)


@pytest.mark.parametrize("status", [403, 500, 503])
def test_unreadable_robots_fails_closed(status):
    c = _client(lambda r: httpx.Response(status) if r.url.path == "/robots.txt" else httpx.Response(200, content=board()))
    with pytest.raises(M.BlockedError):
        M.fetch_html(c, sleep=lambda s: None)


def test_robots_network_error_fails_closed():
    def h(r):
        raise httpx.ConnectError("down")
    with pytest.raises(M.BlockedError):
        M.fetch_html(_client(h), sleep=lambda s: None)


def test_http_block_reported_not_bypassed():
    seen = []
    def h(r):
        seen.append(r.url.path)
        return httpx.Response(404) if r.url.path == "/robots.txt" else httpx.Response(403)
    with pytest.raises(M.BlockedError):
        M.fetch_html(_client(h), sleep=lambda s: None)
    assert seen == ["/robots.txt", "/market/mainboard"]


def test_run_sends_user_agent_rate_limits_and_records_blocked(tmp_path):
    db = str(tmp_path / "t.duckdb")
    uas = []
    def h(r):
        uas.append(r.headers["user-agent"])
        return httpx.Response(200, text="User-agent: *\nDisallow:") if r.url.path == "/robots.txt" else httpx.Response(429)
    with pytest.raises(M.BlockedError):
        M.run(db, _client(h))
    assert all(u == M.UA for u in uas)
    con = connect(db)
    assert retrieval_status(con)["mse_mainboard"]["status"] == "blocked"
    assert classify(quote_summary(con), retrieval_status(con), date(2026, 12, 15)) == ["empty", "blocked"]


def test_fetch_success_path(monkeypatch):
    slept = []
    c = _client(lambda r: httpx.Response(200, text="User-agent: *\nDisallow:") if r.url.path == "/robots.txt" else httpx.Response(200, content=board()))
    assert M.fetch_html(c, sleep=slept.append) == board() and slept == [M.RATE_LIMIT_S]


def test_upsert_never_overwrites_value_with_null(con):
    d = date(2026, 12, 14)
    upsert_quotes(con, [{"trade_date": d, "ticker": "NBM", "open": 8.0, "high": None, "low": None, "close": 8.5, "volume": 10, "turnover_mwk": 85.0}])
    upsert_quotes(con, [{"trade_date": d, "ticker": "NBM", "open": None, "high": 9.0, "low": 7.5, "close": 8.6, "volume": None, "turnover_mwk": None}])
    assert con.execute("SELECT open,high,low,close,volume,turnover_mwk FROM raw_daily_quotes").fetchone() == (8.0, 9.0, 7.5, 8.6, 10, 85.0)


def test_index_merge_null_safe(con):
    d = date(2026, 12, 14)
    upsert_index(con, d, 100.0, 50.0, 25.0, True)
    upsert_index(con, d, 101.0, None, None, True)
    upsert_index(con, d, 5.0, 5.0, 5.0, False)
    assert con.execute("SELECT masi,dsi,fsi FROM masi_index").fetchone() == (101.0, 50.0, 25.0)


def test_mainboard_then_pdf_style_merge_keeps_turnover(con, tmp_path):
    M.ingest_html(con, board(), M.URL, tmp_path, datetime.now(UTC).replace(tzinfo=None))
    upsert_quotes(con, [{"trade_date": date(2026, 12, 14), "ticker": "NBM", "open": None, "high": 12.0, "low": 9.0, "close": 11.5, "volume": 1000}])
    assert con.execute("SELECT open,high,turnover_mwk FROM raw_daily_quotes WHERE ticker='NBM'").fetchone() == (10.0, 12.0, 11500.0)


def test_backfill_dry_run_then_apply(tmp_path):
    d = tmp_path / "snaps"
    d.mkdir()
    (d / "mainboard-a.html").write_bytes(board("11/12/2026", header="11/12/26"))
    (d / "mainboard-b.html").write_bytes(board(symbols=SYMS[:3]))
    db = str(tmp_path / "bf" / "t.duckdb")
    dry = M.backfill_dir(db, d)
    assert [r["status"] for r in dry] == ["valid", "rejected"]
    assert not Path(db).exists()
    done = M.backfill_dir(db, d, apply=True)
    assert done[0]["status"] == "written" and done[0]["trade_date"] == "2026-12-11"
    con = connect(db)
    assert quote_summary(con)["rows"] == 17
    assert (tmp_path / "bf" / "archive" / "mainboard").exists()


def test_classification_states():
    s = lambda rows, n, latest="2026-12-14": {"rows": rows, "sessions": n, "counters": 17, "earliest": latest, "latest": latest}  # noqa: E731
    t = date(2026, 12, 15)
    assert classify(s(0, 0, None), {}, t) == ["empty"]
    assert classify(s(17, 1), {}, t) == ["model_insufficient"]
    assert classify(s(17, 252), {}, t) == ["ok"]
    assert classify(s(17, 252), {}, date(2026, 12, 30)) == ["stale"]
    blocked = {"mse_mainboard": {"fetched_at": "2026-12-15", "status": "blocked"}}
    assert classify(s(17, 252), blocked, t) == ["blocked"]
