# Architecture
```
sources(MSE PDFs/HTML, RBM) -> ingestion (fetch+robots+archive+parse rules) -> validation -> DuckDB
DuckDB -> pipeline.load_panels (corp-action TR index, stale-aware returns) -> features -> models -> predictions
predictions + covariance (Ledoit-Wolf) + ADV -> CVXPY optimizer -> whole-share blotter -> paper trading / dashboard
```
## Modules
ingestion/ retrieval+parsing; data/ DB, schemas, validation, corporate actions, cleaning, coverage; features/ technical, liquidity, fundamentals, macro, pipeline; models/ ridge, lightgbm, ensemble, validation (walk-forward), training, prediction; portfolio/ covariance, optimizer, risk_profiles, allocation, transaction_costs, blotter; backtesting/ engine, execution, metrics, reporting; monitoring/ logging, alerts, health, paper_trading.
## DB schema
Migrations in data/database.py (v1 core tables, v2 supporting, v3 indexes, v4 paper trading). `schema_migrations` tracks versions.
## Key definitions
- Target Y(i,t)=R_i(t,t+20)-R_MASI(t,t+20) on trading-date rows; NaN until horizon elapsed. MASI is a price index (no total-return MASI available assumed).
- Features: mom20/60/120, vol20 (genuine returns only), dist52w, drawdown, trend50, ADV20 (log), zero-trade freq60, trade freq20, bid-ask imbalance, spread (only valid quotes), earnings yield, EY - 364d T-bill, dividend yield and vs 3y median. Winsorized 5/95 and z-scored per date; missing -> 0 plus `_avail` flag.
- Walk-forward: 756-day window, 20-day purge (train dates need t+20 realised before test), 20-day retrain, nested ridge alpha tuning on a purged inner split.
- Covariance: 252d genuine log returns (NaN on stale days), Ledoit-Wolf, tickers with <60 genuine obs excluded, vol floor 0.5x median, scaled x20 to match alpha horizon.
- Optimizer: max w'a - lam w'Sw - gamma|w-w_prev|_1; long-only, sum<=min(max_equity,1-min_tbill), caps=min(max_w, 0.20*ADV/capital), sector cap. Failure raises OptimizationError.
- Backtest execution fallback: decide at close t, trade at t+1 close +/- slippage (default 50 bps, an ASSUMPTION), only if traded, qty <= 20% of that day's value.
## Sources
Base domains only (https://mse.co.mw, https://www.rbm.mw); deep URLs unverified.
