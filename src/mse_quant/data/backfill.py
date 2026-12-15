"""Coverage reporting from what is actually in the database (never inferred)."""
from __future__ import annotations

import pandas as pd


def coverage_report(con) -> dict:
    q = con.execute("SELECT trade_date, ticker FROM raw_daily_quotes").df()
    out: dict = {"quotes": None, "by_counter": {}, "missing_ranges": [], "masi": None, "macro": None, "corporate_actions": None}
    if not q.empty:
        d = pd.to_datetime(q.trade_date)
        out["quotes"] = {"earliest": str(d.min().date()), "latest": str(d.max().date()), "n_dates": int(d.nunique()), "rows": len(q)}
        q["trade_date"] = d
        for t, g in q.groupby("ticker"):
            out["by_counter"][t] = {"first": str(g.trade_date.min().date()), "last": str(g.trade_date.max().date()), "n": len(g)}
        days = pd.Series(sorted(d.unique()))
        gap = days.diff().dt.days
        out["missing_ranges"] = [(str(days[i - 1].date()), str(days[i].date())) for i in gap[gap > 7].index]  # >7 calendar-day gaps
    for name, sql in (("masi", "SELECT min(index_date), max(index_date), count(*) FROM masi_index"),
                      ("macro", "SELECT min(date), max(date), count(*) FROM macro_indicators"),
                      ("corporate_actions", "SELECT min(ex_date), max(ex_date), count(*) FROM corporate_actions")):
        a, b, n = con.execute(sql).fetchone()
        out[name] = {"earliest": str(a) if a else None, "latest": str(b) if b else None, "n": n}
    return out
