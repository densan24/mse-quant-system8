from __future__ import annotations

from datetime import date
from typing import Literal

from pydantic import BaseModel, field_validator, model_validator


class DailyQuote(BaseModel):
    trade_date: date
    ticker: str
    open: float | None = None
    high: float | None = None
    low: float | None = None
    close: float | None = None
    volume: int | None = None
    turnover_mwk: float | None = None
    bid_price: float | None = None
    bid_vol: int | None = None
    ask_price: float | None = None
    ask_vol: int | None = None

    @field_validator("ticker")
    @classmethod
    def _t(cls, v: str) -> str:
        v = v.strip().upper()
        if not v:
            raise ValueError("empty ticker")
        return v

    @field_validator("open", "high", "low", "close", "bid_price", "ask_price")
    @classmethod
    def _p(cls, v):
        if v is not None and v < 0:
            raise ValueError("negative price")
        return v

    @field_validator("volume", "bid_vol", "ask_vol")
    @classmethod
    def _v(cls, v):
        if v is not None and v < 0:
            raise ValueError("negative volume")
        return v

class CorporateAction(BaseModel):
    ex_date: date
    ticker: str
    action_type: Literal["SPLIT", "BONUS", "CASH_DIVIDEND", "OTHER"]
    adjustment_factor: float | None = None  # price multiplier for pre-ex-date prices
    cash_dividend: float | None = None      # MWK per share
    source: str | None = None

    @model_validator(mode="after")
    def _chk(self):
        if self.action_type == "CASH_DIVIDEND" and self.cash_dividend is None:
            raise ValueError("cash dividend requires cash_dividend")
        if self.action_type in ("SPLIT", "BONUS") and not self.adjustment_factor:
            raise ValueError("split/bonus requires adjustment_factor")
        if self.adjustment_factor is not None and self.adjustment_factor <= 0:
            raise ValueError("adjustment_factor must be > 0")
        return self

class MacroRow(BaseModel):
    date: date
    rbm_policy_rate: float | None = None
    tbill_91d: float | None = None
    tbill_182d: float | None = None
    tbill_364d: float | None = None
    headline_inflation: float | None = None
    mwk_usd_rate: float | None = None
