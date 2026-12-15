# PROJECT_STATUS
Last updated: 2026-12-15

## Current production baseline
- MSE Quant currently runs on Railway with persistent DuckDB at /data/mse.duckdb.
- The previous Streamlit dashboard and official MSE HTML/PDF ingestion are deployed.
- Verified production baseline before the React migration: 17 quote rows for 2026-12-14, one quote session, and two index observations. This is not sufficient historical coverage for research models.
- 252 genuine trading sessions are still required before model training/predictions.

## React/Vite migration branch
Branch: feat/react-vite-2026-history-scheduler

Implemented in this branch:
- React + TypeScript + Vite responsive workspace UI with Overview, Market Data (session inventory, price/volume charts), Securities, Index Analytics, Quantitative Rankings, Portfolio Construction, Order Blotter, Backtest Analytics, Data & Model Health and Exports routes, including paper-trading status and macro-indicator views.
- FastAPI endpoints backed by DuckDB, including rankings, validated portfolio construction, saved blotters, backtests and CSV/PDF exports; no demo market observations are served.
- Multi-stage Docker build; API serves the compiled React assets.
- In-process APScheduler daily retrieval at 17:30 Africa/Blantyre, Monday-Friday, with one-worker configuration, persistent lock, dedupe marker and optional failure webhook.
- Historical MSE daily report importer: official listing enumeration, date validation against PDF contents, existing parser checks, idempotent per-session writes, archive hashes and progress status.
- Opt-in one-shot 2026 import via MSE_BACKFILL_2026_ON_START=1; it runs in a background thread and exposes /api/backfill-status?year=2026.
- React typecheck/build added to GitHub Actions.

## Historical data coverage
The official MSE reports archive currently exposes a set of 2026 daily-report candidates. A preliminary inventory found 238 candidate dates, but they have NOT yet been imported into the production DuckDB. Candidate count is not a validated session count. The importer records unavailable, invalid or partial PDFs; report only the successful count after production backfill completes.

## Remaining before production cutover
- CI must pass Python tests, Ruff, Bandit, React typecheck and Vite build.
- Configure Railway to use the repository Dockerfile and /api/health healthcheck, then deploy the React/FastAPI service.
- Enable the one-time 2026 backfill and verify the inventory against the production database.
- Verify the 17:30 CAT scheduler fires after deployment and check audit timestamps on the following trading day.
- Keep Railway service at one replica and one Uvicorn worker.
- Set MSE_ALERT_WEBHOOK_URL if an external failure alert is desired.

No production deployment or production historical import is claimed from this branch until those steps are verified.
