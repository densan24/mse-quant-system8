"""Parser for the official MSE DAILY STOCK NEWS PDF.

The quote fields are parsed from the right edge of each equity row so optional or
blank BUY/SELL cells cannot shift closing price and volume columns. Trailing financial
metrics are shape-checked only; they are not stored as market prices. Unreported
high/low values remain NULL. A one-tick (MK0.01) close/range difference is allowed
because the source publishes rounded values.
"""
from __future__ import annotations

import re
from datetime import date, datetime
from pathlib import Path

_NUM = r"\d[\d,]*(?:\.\d+)?"
_NUM_TOKEN_RX = re.compile(rf"^(?:{_NUM})$")
_TRAILING_TOKEN_RX = re.compile(rf"^(?:{_NUM}|-?{_NUM}|\({_NUM}\))$")
_INTEGER_TOKEN_RX = re.compile(r"^\d[\d,]*$")
ROW_PREFIX_RX = re.compile(
    rf"^(?P<no>\d+)\s+(?:(?P<high>{_NUM})\s+(?P<low>{_NUM})\s+)?"
    rf"(?P<ticker>[A-Z][A-Z0-9]{{1,9}})\s+(?P<rest>.+)$"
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
RANGE_ROUNDING_TOLERANCE = 0.01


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
    if r["high"] is not None and r["low"] is None:
        p.append("high present without low")
    if r["low"] is not None and r["high"] is None:
        p.append("low present without high")
    if r["volume"] == 0 and (r["high"] is not None or r["low"] is not None):
        p.append("high/low present without volume")
    if r["high"] is not None and r["low"] is not None:
        if r["high"] < r["low"]:
            p.append("high < low")
        elif (r["close"] < r["low"] - RANGE_ROUNDING_TOLERANCE
              or r["close"] > r["high"] + RANGE_ROUNDING_TOLERANCE):
            p.append("close outside high/low beyond one-tick rounding tolerance")
    return p


def _parse_equity_row(line: str, trade_date: date) -> tuple[dict | None, str | None]:
    match = ROW_PREFIX_RX.match(line)
    if not match:
        return None, "does not match equity row prefix"
    d = match.groupdict()
    tokens = d["rest"].split()
    if not all(_TRAILING_TOKEN_RX.fullmatch(token) for token in tokens):
        return None, "contains a non-numeric equity field"

    # MSE reports have 5-8 trailing financial columns depending on report vintage.
    # BUY/SELL may be blank in the PDF text extraction, so find the stable fields
    # from the right and permit zero, one, or two unambiguous bid/ask tokens.
    fields = None
    for trailing_count in range(8, 4, -1):
        if len(tokens) < trailing_count + 3:
            continue
        prefix = tokens[:-(trailing_count + 3)]
        prev_close, close, volume = tokens[-(trailing_count + 3):-trailing_count]
        trailing = tokens[-trailing_count:]
        if len(prefix) > 2:
            continue
        if not all(_NUM_TOKEN_RX.fullmatch(token) for token in prefix):
            continue
        if not _NUM_TOKEN_RX.fullmatch(prev_close) or not _NUM_TOKEN_RX.fullmatch(close):
            continue
        if not _INTEGER_TOKEN_RX.fullmatch(volume):
            continue
        fields = (prev_close, close, volume)
        break
    if fields is None:
        return None, "does not contain an unambiguous close, volume, and trailing fields"

    prev_close, close, volume = fields
    row = {
        "trade_date": trade_date,
        "ticker": d["ticker"],
        "open": None,
        "high": _num(d["high"]) if d["high"] else None,
        "low": _num(d["low"]) if d["low"] else None,
        "close": _num(close),
        "volume": int(volume.replace(",", "")),
        "prev_close": _num(prev_close),
    }
    problems = validate_row(row)
    return (row, None) if not problems else (None, "; ".join(problems))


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
        row, reason = _parse_equity_row(ln, trade_date)
        if row is None:
            rejected.append({"line": ln, "reason": reason or "invalid equity row"})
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
