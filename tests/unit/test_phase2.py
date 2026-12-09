# All data below is synthetic and TEST-ONLY; it is never used outside tests.
from datetime import date

import duckdb
import numpy as np
import pandas as pd
import pytest

from mse_quant.data.cleaning import add_valuation_series
from mse_quant.data.corporate_actions import adjust_ticker
from mse_quant.data.database import connect, migrate
from mse_quant.data.schemas import CorporateAction, DailyQuote
from mse_quant.data.validation import validate_corporate_actions, validate_quotes
from mse_quant.ingestion.mse_pdf_parser import parse_lines
from mse_quant.ingestion.mse_scraper import archive


def test_migrate_idempotent():
    con = connect(":memory:")
    assert migrate(con) == [1, 2, 3, 4]
    assert migrate(con) == []
    names = {r[0] for r in con.execute("SHOW TABLES").fetchall()}
    assert {"raw_daily_quotes", "macro_indicators", "corporate_actions", "masi_index"} <= names

def test_db_rejects_duplicate_and_negative():
    con = connect(":memory:"); migrate(con)
    con.execute("INSERT INTO raw_daily_quotes(trade_date,ticker,close,volume) VALUES ('2024-01-02','AAA',10,5)")
    with pytest.raises(duckdb.ConstraintException):
        con.execute("INSERT INTO raw_daily_quotes(trade_date,ticker,close,volume) VALUES ('2024-01-02','AAA',11,5)")
    with pytest.raises(duckdb.ConstraintException):
        con.execute("INSERT INTO raw_daily_quotes(trade_date,ticker,close,volume) VALUES ('2024-01-03','AAA',-1,5)")

def test_schema_validation():
    with pytest.raises(ValueError):
        DailyQuote(trade_date=date(2024, 1, 2), ticker="AAA", close=-1)
    with pytest.raises(ValueError):
        CorporateAction(ex_date=date(2024, 1, 2), ticker="AAA", action_type="SPLIT")

def test_validation_flags_not_drops():
    df = pd.DataFrame({"trade_date": pd.to_datetime(["2024-01-02", "2024-01-03"]), "ticker": ["A", "A"],
                       "open": [10, 10], "high": [10, 12], "low": [10, 10], "close": [10, 12], "volume": [1, 1]})
    iss = validate_quotes(df)
    assert any(i.check == "extreme_move" and i.severity == "flag" for i in iss)
    assert len(df) == 2

def test_ohlc_violation():
    df = pd.DataFrame({"trade_date": pd.to_datetime(["2024-01-02"]), "ticker": ["A"],
                       "open": [10], "high": [9], "low": [8], "close": [9.5], "volume": [1]})
    assert any(i.check == "ohlc" for i in validate_quotes(df))

def test_split_and_dividend_total_return():
    q = pd.DataFrame({"trade_date": pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04"]), "close": [100.0, 50.0, 55.0]})
    a = pd.DataFrame([{"ex_date": "2024-01-03", "action_type": "SPLIT", "adjustment_factor": 0.5, "cash_dividend": None}])
    r = adjust_ticker(q, a)
    assert r.adj_close.tolist() == [50.0, 50.0, 55.0]
    assert r.tr_return.iloc[1] == pytest.approx(0.0)       # split is not a return
    assert r.tr_return.iloc[2] == pytest.approx(0.10)
    d = pd.DataFrame([{"ex_date": "2024-01-04", "action_type": "CASH_DIVIDEND", "adjustment_factor": None, "cash_dividend": 5.0}])
    r2 = adjust_ticker(q.assign(close=[100.0, 100.0, 95.0]), d)
    assert r2.tr_return.iloc[2] == pytest.approx(0.0)      # 95 + 5 dividend = flat

def test_stale_prices_not_returns():
    df = pd.DataFrame({"trade_date": pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]),
                       "close": [10, 10, 11, 11], "volume": [5, 0, 5, 5]})
    r = add_valuation_series(df)
    assert r.is_stale.tolist() == [False, True, False, False]
    assert np.isnan(r.genuine_return.iloc[1]) and np.isnan(r.genuine_return.iloc[2])
    assert r.genuine_return.iloc[3] == pytest.approx(0.0)
    assert r.volume.iloc[1] == 0 and r.close.iloc[1] == 10  # raw preserved

def test_parser_rules_and_rejects():
    rules = {"row_regex": r"^(?P<ticker>[A-Z]+)\s+(?P<open>[\d,\.]+)\s+(?P<high>[\d,\.]+)\s+(?P<low>[\d,\.]+)\s+(?P<close>[\d,\.]+)\s+(?P<volume>[\d,]+)",
             "numeric_fields": ["open", "high", "low", "close", "volume"]}
    rows, rej = parse_lines(["TST 1,000.5 1,010 990 1,005 2,500", "header junk"], date(2024, 1, 2), rules)
    assert rows[0]["close"] == 1005.0 and rows[0]["volume"] == 2500 and rej == ["header junk"]

def test_archive_name_and_checksum(tmp_path):
    m = archive(b"abc", "2024-01-02", root=tmp_path)
    assert m["archive_path"].endswith("2024-01-02_mse.pdf")
    assert m["sha256"] == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"

def test_ca_validation_unknown_ticker():
    q = pd.DataFrame({"trade_date": pd.to_datetime(["2024-01-02"]), "ticker": ["A"]})
    a = pd.DataFrame([{"ex_date": "2024-01-02", "ticker": "ZZZ", "action_type": "SPLIT", "adjustment_factor": 0.5}])
    assert any(i.check == "ca_unknown_ticker" for i in validate_corporate_actions(a, q))
