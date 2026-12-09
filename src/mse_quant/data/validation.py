"""Data-quality checks. Returns Issue records; never mutates or drops data."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass(frozen=True)
class Issue:
    check: str
    severity: str  # "error" | "warning" | "flag"
    ticker: str | None
    trade_date: object | None
    detail: str

def validate_quotes(df: pd.DataFrame, extreme_move: float = 0.15) -> list[Issue]:
    out: list[Issue] = []
    if df.empty:
        return [Issue("empty", "error", None, None, "no rows")]
    for _, r in df[df.duplicated(["trade_date", "ticker"], keep=False)].drop_duplicates(["trade_date", "ticker"]).iterrows():
        out.append(Issue("duplicate", "error", r.ticker, r.trade_date, "duplicate (date,ticker)"))
    for _, r in df[(df[["open", "high", "low", "close"]] < 0).any(axis=1)].iterrows():
        out.append(Issue("negative_price", "error", r.ticker, r.trade_date, "negative price"))
    for _, r in df[df["volume"] < 0].iterrows():
        out.append(Issue("invalid_volume", "error", r.ticker, r.trade_date, "negative volume"))
    ohlc = df.dropna(subset=["open", "high", "low", "close"])
    bad = ohlc[(ohlc.high < ohlc[["open", "close", "low"]].max(axis=1)) | (ohlc.low > ohlc[["open", "close", "high"]].min(axis=1))]
    for _, r in bad.iterrows():
        out.append(Issue("ohlc", "error", r.ticker, r.trade_date, "OHLC relationship violated"))
    for t, g in df.sort_values("trade_date").groupby("ticker"):
        if not g.trade_date.is_monotonic_increasing:
            out.append(Issue("date_order", "error", t, None, "dates not ordered"))
        pc = g.set_index("trade_date")["close"].pct_change()
        for d, v in pc[pc.abs() > extreme_move].items():
            out.append(Issue("extreme_move", "flag", t, d, f"{v:+.1%} move; verify manually, not auto-corrected"))
    return out

def missing_active_counters(today: pd.DataFrame, history: pd.DataFrame, lookback_days: int = 30) -> list[Issue]:
    """Counters seen in the lookback window but absent from today's report."""
    if history.empty or today.empty:
        return []
    d = today.trade_date.max()
    recent = history[history.trade_date >= d - pd.Timedelta(days=lookback_days)]
    missing = set(recent.ticker) - set(today.ticker)
    return [Issue("missing_counter", "warning", t, d, "active recently but absent today") for t in sorted(missing)]

def validate_macro(df: pd.DataFrame, max_gap_days: int = 45) -> list[Issue]:
    out = []
    if df.empty:
        return [Issue("macro_empty", "error", None, None, "no macro rows")]
    s = pd.to_datetime(df["date"]).sort_values()
    for a, b in zip(s.iloc[:-1], s.iloc[1:]):
        if (b - a).days > max_gap_days:
            out.append(Issue("macro_gap", "warning", None, a, f"gap {(b-a).days}d to {b.date()}"))
    for c in ["tbill_91d", "tbill_182d", "tbill_364d", "rbm_policy_rate", "headline_inflation"]:
        if c in df and df[c].isna().all():
            out.append(Issue("macro_missing", "warning", None, None, f"{c} entirely missing"))
    return out

def validate_corporate_actions(actions: pd.DataFrame, quotes: pd.DataFrame) -> list[Issue]:
    out = []
    known = set(quotes.ticker) if not quotes.empty else set()
    for _, r in actions.iterrows():
        if known and r.ticker not in known:
            out.append(Issue("ca_unknown_ticker", "error", r.ticker, r.ex_date, "no quotes for ticker"))
        if r.action_type in ("SPLIT", "BONUS") and not (0 < r.adjustment_factor <= 1.0):
            out.append(Issue("ca_factor", "warning", r.ticker, r.ex_date, f"factor {r.adjustment_factor} outside (0,1]; confirm (reverse split?)"))
    return out
