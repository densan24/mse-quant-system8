"""NULL-safe upserts. A later source may add or correct a value but never erase one with NULL."""
from __future__ import annotations

QUOTE_COLS = ("open", "high", "low", "close", "volume", "turnover_mwk")


def upsert_quotes(con, rows: list[dict]) -> int:
    """Insert or merge rows keyed by (trade_date, ticker). NULL in a new row keeps the stored value."""
    sets = ", ".join(f"{c}=coalesce(excluded.{c}, raw_daily_quotes.{c})" for c in QUOTE_COLS)
    for r in rows:
        con.execute(
            f"INSERT INTO raw_daily_quotes(trade_date,ticker,{','.join(QUOTE_COLS)}) VALUES (?,?,?,?,?,?,?,?) "
            f"ON CONFLICT (trade_date,ticker) DO UPDATE SET {sets}",
            [r["trade_date"], r["ticker"], *[r.get(c) for c in QUOTE_COLS]],
        )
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
