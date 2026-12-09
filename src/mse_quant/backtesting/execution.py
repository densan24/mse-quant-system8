"""Fallback execution model (documented): orders decided with data through day t execute on day t+1 at that day's
close adjusted by slippage_bps against the trader, only if the ticker traded (volume>0) on t+1, and quantity is
capped at max_adv_fraction of that day's traded value. Where next-day bid/ask exists, callers may pass it as
`quote` (buy at ask, sell at bid) instead."""
from __future__ import annotations


def exec_price(side: str, close: float, slippage_bps: float, quote: dict | None = None) -> float:
    if quote and side == "BUY" and quote.get("ask", 0) > 0:
        return quote["ask"]
    if quote and side == "SELL" and quote.get("bid", 0) > 0:
        return quote["bid"]
    s = slippage_bps / 1e4
    return close * (1 + s) if side == "BUY" else close * (1 - s)
