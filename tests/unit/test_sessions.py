from datetime import date

from mse_quant.ingestion.sessions import enumerate_daily_reports


def test_enumerates_only_daily_reports_for_requested_year():
    html = """
    <table>
      <tr><td><span>Daily 02 January 2026</span></td><td>Daily Reports</td><td>02 January 2026</td><td><a href="/market/reports/4949">PDF</a></td></tr>
      <tr><td><span>Weekly Summary Report 02 January 2026</span></td><td>Weekly Reports</td><td>02 January 2026</td><td><a href="/market/reports/4950">PDF</a></td></tr>
      <tr><td><span>Daily 31 December 2025</span></td><td>Daily Reports</td><td>31 December 2025</td><td><a href="/market/reports/4948">PDF</a></td></tr>
      <tr><td><span>Daily 05 January 2026</span></td><td>Daily Reports</td><td>05 January 2026</td><td><a href="/market/reports/4951">PDF</a></td></tr>
    </table>
    """
    rows = enumerate_daily_reports(html, 2026)
    assert [r["published"] for r in rows] == [date(2026, 1, 2), date(2026, 1, 5)]
    assert rows[0]["url"] == "https://mse.co.mw/market/reports/4949"


def test_empty_listing_does_not_infer_weekdays():
    assert enumerate_daily_reports("<table></table>", 2026) == []
