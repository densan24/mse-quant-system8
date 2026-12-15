"""Parser for the official MSE "DAILY STOCK NEWS" PDF (https://mse.co.mw/market/reports).

Layout verified against report 5298 (as on 14/12/2026). Equity table rows look like:

    <no> [<high> <low>] <CODE> <A> <B> <prev_close> <close> <volume> <7 ratio/size columns...>

High/Low prefix columns exist only for counters that traded (volume > 0). Columns A and B (the
header's BUY/SELL block) are ambiguous in extracted text and are NOT stored. The column named
prev_close equals the LDCP shown in the report's Gainers/Losers tables (cross-checked in tests).
Nothing is estimated: unavailable fields are NULL. Rejected lines are returned for audit.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

_NUM = r"\d[\d,]*(?:\.\d+)?"
# Negative financial metrics in historical reports are formatted in parentheses.
# They occur only in trailing columns, which are checked for row shape but not stored.
_TRAILING_NUM = rf"(?:\({_NUM}\)|-?{_NUM})"
ROW_RX = re.compile(
    rf"^(?P<no>\d+)\s+(?:(?P<high>{_NUM})\s+(?P<low>{_NUM})\s+)?(?P<ticker>[A-Z][A-Z0-9]{{1,9}})\s+"
    rf"(?P<a>{_NUM})\s+(?P<b>{_NUM})\s+(?P<prev_close>{_NUM})\s+(?P<close>{_NUM})\s+(?P<volume>\d[\d,]*)(?P<rest>(?:\s+{_TRAILING_NUM}){{5,}})$"
)
WEIGHTED_RX = re.compile(r"^Weighted Average:\s+(?P<volume>\d[\d,]*)\s+")
AS_ON_RX = re.compile(r"As On Date:\s*(\d{1,2}/\d{1,2}/\d{4})")
INDEX_DATES_RX = re.compile(r"^(\d{1,2}/\d{1,2}/\d{4})\s+(\d{1,2}/\d{1,2}/\d{4})\s+Change$")
INDEX_ROWS = {
    "Foreign Share Index": "fsi",
    "Malawi All Share Index": "masi",
    "Domestic Share Index": "dsi",
}
SNAPSHOT_RX = re.compile(rf"^(?P<mcap>{_NUM})\s+(?P<turnover>{_NUM})\s+(?P<deals>\d+)$")


def _num(s: str) -> float:
    return float(s.replace(",", ""))


def _d(s: str) -> date:
    return datetime.strptime(s, "%d/%m/%Y").date()


def extract_lines(pdf_path: str | Path) -> list[str]:
    import pdfplumber
    out: list[str] = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        for page in pdf.pages:
            out += (page.extract_text() or "").splitlines()
    return out


def validate_row(r: dict) -> list[str]:
    """Return a list of problems; empty means the row is acceptable."""
    p = []
    if not r["close"] > 0:
        p.append("close <= 0")
    if r["volume"] < 0:
        p.append("negative volume")
    traded = r["volume"] > 0
    if traded and (r["high"] is None or r["low"] is None):
        p.append("traded but no high/low")
    if not traded and (r["high"] is not None or r["low"] is not None):
        p.append("high/low present without volume")
    if r["high"] is not None and r["low"] is not None:
        if r["high"] < r["low"]:
            p.append("high < low")
        elif not (r["low"] <= r["close"] <= r["high"]):
            p.append("close outside high/low")
    return p


def parse_report(lines: list[str]) -> dict:
    """Parse extracted lines. Returns trade_date, quotes, index rows, rejected lines, checks and counters."""
    text = "\n".join(lines)
    m = AS_ON_RX.search(text)
    if not m:
        raise ValueError("report date ('As On Date:') not found")
    trade_date = _d(m.group(1))
    quotes: list[dict] = []
    rejected: list[dict] = []
    weighted_volume = None
    in_table = False
    for ln in (x.strip() for x in lines):
        if ln.startswith("No.") and "MSE Code" in ln:
            in_table = True
            continue
        w = WEIGHTED_RX.match(ln)
        if w:
            weighted_volume = int(w.group("volume").replace(",", ""))
            in_table = False
            continue
        if not in_table or not re.match(r"^\d+\s", ln):
            continue
        g = ROW_RX.match(ln)
        if not g:
            rejected.append({"line": ln, "reason": "does not match equity row layout"})
            continue
        d = g.groupdict()
        row = {
            "trade_date": trade_date, "ticker": d["ticker"],
            "open": None,
            "high": _num(d["high"]) if d["high"] else None,
            "low": _num(d["low"]) if d["low"] else None,
            "close": _num(d["close"]), "volume": int(d["volume"].replace(",", "")),
            "prev_close": _num(d["prev_close"]),
        }
        problems = validate_row(row)
        if problems:
            rejected.append({"line": ln, "reason": "; ".join(problems)})
        else:
            quotes.append(row)

    # Index block
    index_rows: list[dict] = []
    dates = None
    values: dict[str, tuple[float, float]] = {}
    for ln in (x.strip() for x in lines):
        di = INDEX_DATES_RX.match(ln)
        if di:
            dates = (_d(di.group(1)), _d(di.group(2)))
            continue
        for label, key in INDEX_ROWS.items():
            if ln.startswith(label + " "):
                nums = re.findall(r"-?\d[\d,]*\.\d+", ln[len(label):])
                if len(nums) == 3:
                    values[key] = (_num(nums[0]), _num(nums[1]))
    snapshot = None
    for i, ln in enumerate(lines):
        if ln.startswith("Market Capitalisation") and i + 1 < len(lines):
            s = SNAPSHOT_RX.match(lines[i + 1].strip())
            if s:
                snapshot = {"market_cap_mkmn": _num(s["mcap"]), "turnover_mwk": _num(s["turnover"]), "deals": int(s["deals"])}
    if dates and {"masi", "dsi", "fsi"} <= values.keys():
        for idx, dt in enumerate(dates):
            index_rows.append({"index_date": dt, "is_report_date": idx == 0,
                               **{k: values[k][idx] for k in ("masi", "dsi", "fsi")}})

    checks = {
        "rows_parsed": len(quotes), "rows_rejected": len(rejected),
        "volume_sum": sum(q["volume"] for q in quotes), "weighted_average_volume": weighted_volume,
        "volume_matches_report_total": weighted_volume is not None and sum(q["volume"] for q in quotes) == weighted_volume and not rejected,
        "index_date_matches_report": bool(dates) and dates[0] == trade_date,
    }
    return {"trade_date": trade_date, "quotes": quotes, "index": index_rows, "rejected": rejected, "snapshot": snapshot, "checks": checks}
