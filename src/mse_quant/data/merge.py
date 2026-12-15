"""NULL-safe upserts. A later source may add or correct a value but never erase one with NULL."""
from __future__ import annotations

QUOTE_COLS = ("open", "high", "low", "close", "volume", "turnover_mwk")

# Static statement: QUOTE_COLS is a fixed module constant, so no runtime SQL string building.
_UPSERT_QUOTES_SQL = """INSERT INTO raw_daily_quotes(trade_date,ticker,open,high,low,close,volume,turnover_mwk)
VALUES (?,?,?,?,?,?,?,?)
ON CONFLICT (trade_date,ticker) DO UPDATE SET
open=coalesce(excluded.open, raw_daily_quotes.open),
high=coalesce(excluded.high, raw_daily_quotes.high),
low=coalesce(excluded.low, raw_daily_quotes.low),
close=coalesce(excluded.close, raw_daily_quotes.close),
volume=coalesce(excluded.volume, raw_daily_quotes.volume),
turnover_mwk=coalesce(excluded.turnover_mwk, raw_daily_quotes.turnover_mwk)"""


def upsert_quotes(con, rows: list[dict]) -> int:
    """Insert or merge rows keyed by (trade_date, ticker). NULL in a new row keeps the stored value."""
    for r in rows:
        con.execute(_UPSERT_QUOTES_SQL, [r["trade_date"], r["ticker"], *[r.get(c) for c in QUOTE_COLS]])
    return len(rows)


def upsert_index(con, index_date, masi, dsi, fsi, is_report_date: bool) -> None:
    """Report-date rows merge NULL-safely; prior-day rows never touch an existing row."""
    if is_report_date:
        con.execute(
            "INSERT INTO masi_index(index_date,masi,dsi,fsi) VALUES (?,?,?,?) ON CONFLICT (index_date) DO UPDATE SET "
            "masi=coalesce(excluded.masi, masi_index.masi), dsi=coalesce(excluded.dsi, masi_index.dsi), "
            "fsi=coalesce(excluded.fsi, masi_index.fsi)", [index_date, masi, dsi, fsi])
    else:
        con.execute("INSERT INTO masi_index(index_date,masi,dsi,fsi) VALUES (?,?,?,?) ON CONFLICT DO NOTHING",
                    [index_date, masi, dsi, fsi])
