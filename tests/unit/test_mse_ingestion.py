"""Parser tests against text captured from the official MSE report 5298 (14/12/2026). See tests/fixtures/README.md."""
from datetime import date
from pathlib import Path

import pytest

from mse_quant.ingestion.sessions import enumerate_daily_reports

from mse_quant.data.database import connect, migrate
from mse_quant.ingestion import mse_pdf_parser as P
from mse_quant.ingestion.ingest_mse import latest_daily_report, write_report

LINES = (Path(__file__).parent.parent / "fixtures" / "mse_daily_report_5298_extracted.txt").read_text().splitlines()


def test_parse_captured_report():
    r = P.parse_report(LINES)
    assert r["trade_date"] == date(2026, 12, 14)
    assert len(r["quotes"]) == 17 and not r["rejected"]
    q = {x["ticker"]: x for x in r["quotes"]}
    assert q["FDHB"]["close"] == 419.41 and q["FDHB"]["high"] == 440.01 and q["FDHB"]["low"] == 410.0 and q["FDHB"]["volume"] == 19702
    assert q["NICO"]["volume"] == 0 and q["NICO"]["high"] is None and q["NICO"]["close"] == 1299.79
    assert q["OMU"]["close"] == 3300.0 and q["TNM"]["close"] == 18.05
    assert r["checks"]["volume_sum"] == r["checks"]["weighted_average_volume"] == 247966
    assert r["checks"]["volume_matches_report_total"]


def test_parenthesized_financial_metrics_do_not_reject_daily_report():
    historical = []
    for line in LINES:
        if " BHL " in line:
            parts = line.split()
            assert parts[3] == "BHL"
            parts[9:] = ["0.00", "0.00", "(1.56)", "(64.27)", "1.36",
                         "88,056.26", "(1,370.11)", "5,878,254,935"]
            line = " ".join(parts)
        historical.append(line)
    result = P.parse_report(historical)
    assert not result["rejected"]
    assert any(row["ticker"] == "BHL" for row in result["quotes"])
    assert result["checks"]["volume_matches_report_total"]


def test_one_tick_close_range_rounding_is_accepted():
    adjusted = []
    for line in LINES:
        if " NBM " in line:
            line = ("8 11,449.99 11,449.97 NBM 0.00 11,449.97 11,450.00 "
                    "11,450.00 1,578 126.35 1.10 1.91 52.27 19.91 "
                    "5,346,368.40 102,283.00 466,931,738")
        if line.startswith("Weighted Average:"):
            line = line.replace("247,966", "246,762", 1)
        adjusted.append(line)
    result = P.parse_report(adjusted)
    nbm = next(row for row in result["quotes"] if row["ticker"] == "NBM")
    assert nbm["high"] == 11449.99 and nbm["low"] == 11449.97 and nbm["close"] == 11450.0
    assert not result["rejected"]
    assert result["checks"]["volume_matches_report_total"]


def test_blank_buy_sell_cells_do_not_shift_close_or_volume():
    adjusted = []
    for line in LINES:
        if " ICON " in line:
            line = ("5 ICON 16.95 16.95 0 0.29 1.82 22.90 4.37 0.73 "
                    "106,679.60 24,424.49 6,680,000,000")
        if line.startswith("Weighted Average:"):
            line = line.replace("247,966", "242,189", 1)
        adjusted.append(line)
    result = P.parse_report(adjusted)
    icon = next(row for row in result["quotes"] if row["ticker"] == "ICON")
    assert icon["prev_close"] == 16.95 and icon["close"] == 16.95 and icon["volume"] == 0
    assert icon["high"] is None and icon["low"] is None
    assert not result["rejected"]
    assert result["checks"]["volume_matches_report_total"]


def test_traded_row_with_unreported_high_low_is_kept_with_null_range():
    adjusted = []
    for line in LINES:
        if " TNM " in line:
            line = ("16 TNM 31.00 31.47 31.07 31.47 1,863 0.00 0.00 2.77 "
                    "36.10 7.00 363,201.58 10,060.00 11,541,200,375")
        if line.startswith("Weighted Average:"):
            line = line.replace("247,966", "249,829", 1)
        adjusted.append(line)
    result = P.parse_report(adjusted)
    tnm = next(row for row in result["quotes"] if row["ticker"] == "TNM")
    assert tnm["prev_close"] == 31.07 and tnm["close"] == 31.47 and tnm["volume"] == 1863
    assert tnm["high"] is None and tnm["low"] is None
    assert not result["rejected"]
    assert result["checks"]["volume_matches_report_total"]


def test_prev_close_matches_report_ldcp_table():
    q = {x["ticker"]: x for x in P.parse_report(LINES)["quotes"]}
    assert q["NBM"]["prev_close"] == 8346.59 and q["FDHB"]["prev_close"] == 439.99


def test_index_rows():
    idx = {r["index_date"]: r for r in P.parse_report(LINES)["index"]}
    assert idx[date(2026, 12, 14)]["masi"] == 442664.91 and idx[date(2026, 12, 14)]["fsi"] == 79712.17 and idx[date(2026, 12, 14)]["dsi"] == 331337.68
    assert idx[date(2026, 12, 11)]["masi"] == 448344.99


def test_bad_rows_rejected_not_dropped():
    bad = [ln.replace("99.79 99.78 AIRTEL", "99.78 99.79 AIRTEL") if "AIRTEL" in ln else ln for ln in LINES]
    bad.insert(bad.index(next(x for x in bad if x.startswith("Weighted"))), "18 JUNK garbage")
    r = P.parse_report(bad)
    assert any("AIRTEL" in x["line"] and "high < low" in x["reason"] for x in r["rejected"])
    assert any("JUNK" in x["line"] for x in r["rejected"])
    assert not r["checks"]["volume_matches_report_total"]


def test_write_is_idempotent():
    con = connect(":memory:"); migrate(con)
    r = P.parse_report(LINES)
    write_report(con, r); write_report(con, r)
    assert con.execute("select count(*) from raw_daily_quotes").fetchone()[0] == 17
    assert con.execute("select count(*) from masi_index").fetchone()[0] == 2


def test_listing_picks_newest_daily():
    html = ('<tr> <td><span>Daily 11 December 2026</span></td> <td>Daily Reports</td> <td>11 December 2026</td> <td><a class="b" href="https://x/1"></a></td></tr>'
            '<tr> <td><span>Daily 14 December 2026</span></td> <td>Daily Reports</td> <td>14 December 2026</td> <td><a class="b" href="https://x/2"></a></td></tr>'
            '<tr> <td><span>Weekly</span></td> <td>Weekly Reports</td> <td>15 December 2026</td> <td><a class="b" href="https://x/3"></a></td></tr>')
    assert latest_daily_report(html)["url"] == "https://x/2"


def test_latest_report_window_ignores_older_duplicate_dates():
    html = (
        '<tr><td><span>Daily 07 May 2025</span></td><td>Daily Reports</td><td>07 May 2025</td><td><a href="https://x/4696"></a></td></tr>'
        '<tr><td><span>Daily 07 May 2025 revised</span></td><td>Daily Reports</td><td>07 May 2025</td><td><a href="https://x/4697"></a></td></tr>'
        '<tr><td><span>Daily 29 December 2025</span></td><td>Daily Reports</td><td>29 December 2025</td><td><a href="https://x/1"></a></td></tr>'
        '<tr><td><span>Daily 30 December 2025</span></td><td>Daily Reports</td><td>30 December 2025</td><td><a href="https://x/2"></a></td></tr>'
    )
    reports = enumerate_daily_reports(html, 2025, latest=2)
    assert [item["published"] for item in reports] == [date(2025, 12, 29), date(2025, 12, 30)]


def test_latest_report_window_rejects_conflicting_duplicates_inside_window():
    html = (
        '<tr><td><span>Daily 29 December 2025</span></td><td>Daily Reports</td><td>29 December 2025</td><td><a href="https://x/1"></a></td></tr>'
        '<tr><td><span>Daily 30 December 2025</span></td><td>Daily Reports</td><td>30 December 2025</td><td><a href="https://x/2"></a></td></tr>'
        '<tr><td><span>Daily 30 December 2025 revised</span></td><td>Daily Reports</td><td>30 December 2025</td><td><a href="https://x/3"></a></td></tr>'
    )
    with pytest.raises(ValueError, match="duplicate daily reports for 2025-12-30"):
        enumerate_daily_reports(html, 2025, latest=2)
