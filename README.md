# MSE Quant System

MSE Quant is a Malawi Stock Exchange market-data and quantitative research workspace. It is research and decision-support software; it does not place trades.

## Architecture
- Frontend: React, TypeScript and Vite in frontend/.
- API: FastAPI in src/mse_quant/api/, serving JSON endpoints and the compiled React app.
- Storage: DuckDB on the Railway persistent volume at /data/mse.duckdb.
- Retrieval: official MSE mainboard HTML and official daily stock-news PDFs, with source provenance and audit history.
- Scheduler: one in-process APScheduler worker at 17:30 Africa/Blantyre, Monday-Friday. Production uses one Uvicorn worker and a persistent lock to protect DuckDB's single-writer model.

## Local development
Install Python dependencies:
    python3.11+ -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    export PYTHONPATH=src
    export MSE_DB_PATH=./data/database/mse.duckdb

Run the API:
    uvicorn mse_quant.api.main:app --host 0.0.0.0 --port 8080 --workers 1

In another terminal:
    cd frontend
    npm install
    npm run dev

Vite proxies /api to the local API at port 8080. Production builds the frontend in the multi-stage Dockerfile and FastAPI serves frontend/dist.

## Historical 2026 import
The official MSE reports archive exposes dated daily reports for 2026. The importer discovers dates from actual Daily Reports listing rows, not from weekdays.

Dry-run (downloads and validates, does not write quote rows):
    PYTHONPATH=src python -m mse_quant.ingestion.sessions --year 2026 --db /data/mse.duckdb

Apply the validated sessions:
    PYTHONPATH=src python -m mse_quant.ingestion.sessions --year 2026 --apply --db /data/mse.duckdb

Each PDF is checked against the listing's published date and the date printed inside the report. Imports are idempotent and each session is committed independently. Progress is written to mse-2026-backfill-status.json beside the database. Failed reports are listed; no dates or prices are fabricated.

For the production one-time startup import, set MSE_BACKFILL_2026_ON_START=1. A completion marker in the persistent data directory prevents the import from running again after successful completion. Monitor GET /api/backfill-status?year=2026.

## Daily retrieval
The API process schedules MSE retrieval at 17:30 Africa/Blantyre on weekdays (15:30 UTC). The job fetches the current mainboard and newest daily PDF, respects robots.txt and source rate limits, and uses a persistent lock/marker to prevent overlapping or duplicate daily runs. Optional failure webhook: MSE_ALERT_WEBHOOK_URL.

Only source-reported trading dates are stored. Weekends, holidays and non-trading days do not create empty or synthetic sessions.

## API endpoints
- GET /api/health
- GET /api/summary
- GET /api/quotes?ticker=NBM&limit=100&offset=0
- GET /api/sessions?year=2026 and /api/macro
- GET /api/schedule
- GET /api/securities
- GET /api/series?ticker=NBM
- GET /api/indices
- GET /api/ingestion
- GET /api/backfill-status?year=2026
- GET /api/portfolio and /api/portfolio/config
- POST /api/portfolio/construct and GET /api/portfolio/latest
- GET /api/rankings, /api/backtests, /api/health-details, /api/schedule
- GET /api/export/quotes|rankings|backtests?format=csv|pdf

## Research guardrails
- All visible market values come from DuckDB records; empty states are explicit.
- The 252 genuine trading-session threshold remains in force before model training/prediction.
- Historical imports and daily retrieval preserve provenance and are idempotent.
- No raw MSE PDFs/HTML snapshots or bulk quote exports are committed to GitHub.
- Verify MSE publication terms and any commercial-use restrictions before redistribution or commercial use.

## Tests
    PYTHONPATH=src pytest -q
    ruff check src tests *.py
    bandit -q -r src -ll
    cd frontend && npm install && npm run typecheck && npm run build


## Portfolio construction and transaction costs

Portfolio construction requires (1) at least 252 genuine trading sessions, (2) stored model predictions, (3) sufficient genuine market panels and (4) a complete transaction-cost schedule. The repository intentionally leaves `config/transaction_costs.yaml` rates null: brokerage is broker-specific and exchange / statutory charges must be taken from current published schedules. Never infer or hard-code missing rates.

When no schedule is configured, the Portfolio construction screen accepts rates entered by the operator as percentages, plus the source/document reference and effective date. The operator must confirm that the rates were checked against that schedule. Those assumptions apply to that construction run only, are recorded with the rebalance output, and are explicitly marked **user supplied / not independently verified**. They are not silently saved as system-wide verified defaults. To establish a system-wide verified schedule, update `config/transaction_costs.yaml` from the current broker schedule and official MSE / regulator notices, record the source and effective date, and set `verified: true` only after documentary review.

A successful construction is a research allocation and draft order blotter only; it does not place trades or guarantee execution. Review liquidity, stale prices, market suspensions, concentration, fees and the returned warnings before acting.
