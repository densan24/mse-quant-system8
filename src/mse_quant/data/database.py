"""DuckDB access and versioned migrations."""
from __future__ import annotations

from pathlib import Path

import duckdb

MIGRATIONS: list[tuple[int, str, str]] = [
(1, "core_tables", """
CREATE TABLE IF NOT EXISTS raw_daily_quotes(
  trade_date DATE NOT NULL, ticker VARCHAR NOT NULL,
  open DOUBLE, high DOUBLE, low DOUBLE, close DOUBLE, volume BIGINT, turnover_mwk DOUBLE,
  bid_price DOUBLE, bid_vol BIGINT, ask_price DOUBLE, ask_vol BIGINT,
  PRIMARY KEY(trade_date, ticker),
  CHECK(close IS NULL OR close >= 0), CHECK(volume IS NULL OR volume >= 0));
CREATE TABLE IF NOT EXISTS fundamentals(
  report_date DATE NOT NULL, ticker VARCHAR NOT NULL, eps DOUBLE, dps DOUBLE, pe_ratio DOUBLE,
  dividend_yield DOUBLE, book_value DOUBLE, sector VARCHAR, PRIMARY KEY(report_date, ticker));
CREATE TABLE IF NOT EXISTS macro_indicators(
  date DATE NOT NULL PRIMARY KEY, rbm_policy_rate DOUBLE, tbill_91d DOUBLE, tbill_182d DOUBLE,
  tbill_364d DOUBLE, headline_inflation DOUBLE, mwk_usd_rate DOUBLE);
CREATE TABLE IF NOT EXISTS corporate_actions(
  ex_date DATE NOT NULL, ticker VARCHAR NOT NULL, action_type VARCHAR NOT NULL,
  adjustment_factor DOUBLE, cash_dividend DOUBLE, source VARCHAR,
  PRIMARY KEY(ex_date, ticker, action_type),
  CHECK(action_type IN ('SPLIT','BONUS','CASH_DIVIDEND','OTHER')),
  CHECK(adjustment_factor IS NULL OR adjustment_factor > 0),
  CHECK(cash_dividend IS NULL OR cash_dividend >= 0));
CREATE TABLE IF NOT EXISTS model_runs(
  model_run_id VARCHAR PRIMARY KEY, run_ts TIMESTAMP NOT NULL, model_name VARCHAR, train_start DATE,
  train_end DATE, params_json VARCHAR, metrics_json VARCHAR, status VARCHAR);
CREATE TABLE IF NOT EXISTS model_predictions(
  run_date DATE NOT NULL, ticker VARCHAR NOT NULL, predicted_excess_return DOUBLE,
  liquidity_score DOUBLE, risk_rank INTEGER, model_run_id VARCHAR, PRIMARY KEY(run_date, ticker));
"""),
(2, "supporting_tables", """
CREATE TABLE IF NOT EXISTS ingestion_audit_log(
  id BIGINT PRIMARY KEY, source VARCHAR NOT NULL, url VARCHAR, fetched_at TIMESTAMP NOT NULL,
  archive_path VARCHAR, sha256 VARCHAR, extraction_status VARCHAR NOT NULL, rows_parsed INTEGER, message VARCHAR);
CREATE UNIQUE INDEX IF NOT EXISTS ux_audit_sha ON ingestion_audit_log(source, sha256);
CREATE TABLE IF NOT EXISTS data_sources(
  source VARCHAR PRIMARY KEY, base_url VARCHAR, listing_url VARCHAR, status VARCHAR, last_verified TIMESTAMP, notes VARCHAR);
CREATE TABLE IF NOT EXISTS trading_calendar(trade_date DATE PRIMARY KEY, is_trading_day BOOLEAN NOT NULL, note VARCHAR);
CREATE TABLE IF NOT EXISTS masi_index(index_date DATE PRIMARY KEY, masi DOUBLE NOT NULL CHECK(masi > 0), dsi DOUBLE, fsi DOUBLE);
CREATE TABLE IF NOT EXISTS portfolio_holdings(
  as_of DATE NOT NULL, portfolio_id VARCHAR NOT NULL, ticker VARCHAR NOT NULL, shares BIGINT NOT NULL CHECK(shares >= 0),
  PRIMARY KEY(as_of, portfolio_id, ticker));
CREATE TABLE IF NOT EXISTS portfolio_rebalances(
  rebalance_id VARCHAR PRIMARY KEY, as_of DATE NOT NULL, portfolio_id VARCHAR, risk_profile VARCHAR,
  capital_mwk DOUBLE, status VARCHAR, details_json VARCHAR);
CREATE TABLE IF NOT EXISTS transaction_cost_schedules(
  schedule_id VARCHAR PRIMARY KEY, effective_from DATE, brokerage_rate DOUBLE, mse_levy_rate DOUBLE,
  stamp_duty_rate DOUBLE, other_rate DOUBLE, source VARCHAR, verified BOOLEAN NOT NULL DEFAULT FALSE);
CREATE TABLE IF NOT EXISTS backtest_results(
  backtest_id VARCHAR PRIMARY KEY, run_ts TIMESTAMP, config_json VARCHAR, metrics_json VARCHAR, curve_json VARCHAR);
"""),
(3, "indexes", """
CREATE INDEX IF NOT EXISTS ix_quotes_ticker ON raw_daily_quotes(ticker, trade_date);
CREATE INDEX IF NOT EXISTS ix_actions_ticker ON corporate_actions(ticker, ex_date);
"""),
(4, "paper_trading", """
CREATE TABLE IF NOT EXISTS paper_trades(
  trade_date DATE NOT NULL, portfolio_id VARCHAR NOT NULL, ticker VARCHAR NOT NULL, action VARCHAR, shares BIGINT,
  sim_price DOUBLE, slippage_bps DOUBLE, est_cost DOUBLE, is_simulated BOOLEAN NOT NULL DEFAULT TRUE,
  PRIMARY KEY(trade_date, portfolio_id, ticker));
CREATE TABLE IF NOT EXISTS paper_nav(
  nav_date DATE NOT NULL, portfolio_id VARCHAR NOT NULL, nav_mwk DOUBLE, cash_mwk DOUBLE, tbill_target_mwk DOUBLE,
  masi DOUBLE, model_ic DOUBLE, weights_json VARCHAR, PRIMARY KEY(nav_date, portfolio_id));
"""),
]

def connect(path: str | Path = "data/database/mse.duckdb") -> duckdb.DuckDBPyConnection:
    if str(path) != ":memory:":
        Path(path).parent.mkdir(parents=True, exist_ok=True)
    return duckdb.connect(str(path))

def migrate(con: duckdb.DuckDBPyConnection) -> list[int]:
    """Apply pending migrations; idempotent. Returns versions applied this call."""
    con.execute("CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY, name VARCHAR, applied_at TIMESTAMP DEFAULT now())")
    done = {r[0] for r in con.execute("SELECT version FROM schema_migrations").fetchall()}
    applied = []
    for v, name, sql in MIGRATIONS:
        if v in done:
            continue
        con.execute("BEGIN")
        try:
            for stmt in [s for s in sql.split(";") if s.strip()]:
                con.execute(stmt)
            con.execute("INSERT INTO schema_migrations(version,name) VALUES (?,?)", [v, name])
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
        applied.append(v)
    return applied
