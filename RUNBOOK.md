# Production runbook

## Runtime
Production is a single FastAPI/Uvicorn process serving the React/Vite build. DuckDB is stored at /data/mse.duckdb on the Railway persistent volume. Keep the service at one replica and one Uvicorn worker; the scheduled writer and API readers share one process. The ingestion lock at /data/mse-ingestion.lock prevents concurrent writes.

Health: GET /api/health. Data summary: GET /api/summary. Retrieval audit: GET /api/ingestion.

## Daily retrieval
The FastAPI startup starts APScheduler. The scheduled job runs Monday-Friday at 17:30 Africa/Blantyre (15:30 UTC). It fetches the official mainboard HTML and latest official daily PDF. The sources are checked independently; one source failure does not erase values from the other. A success marker in /data/mse-ingestion-last-success.json avoids duplicate retrieval after a same-day restart.

Optional failure webhook: set MSE_ALERT_WEBHOOK_URL to a private webhook endpoint. Scheduler failures are also written to application logs and the DuckDB ingestion audit.

No weekday is assumed to be a trading day. The exchange's own report date is authoritative.

## Load 2026 daily sessions
The official reports archive lists dated daily reports. To inspect the available dates without writing to the DB:
    PYTHONPATH=src python -m mse_quant.ingestion.sessions --year 2026 --db /data/mse.duckdb

To import all validated reports:
    PYTHONPATH=src python -m mse_quant.ingestion.sessions --year 2026 --apply --db /data/mse.duckdb

The importer:
- enumerates only listing rows marked Daily Reports for the selected year;
- checks the listing date against the date printed in each PDF;
- validates parsed equity rows, report volume totals and index dates;
- archives each PDF in /data/archive/pdf with a SHA-256 hash;
- writes each session in its own transaction and merges NULL-safely;
- records progress in /data/mse-2026-backfill-status.json.

For the one-time production startup import, set Railway variable MSE_BACKFILL_2026_ON_START=1 and redeploy. The API starts serving while the import runs in a background thread. Poll GET /api/backfill-status?year=2026. On successful completion a persistent marker prevents another run. If the import is partial, inspect failed session URLs/errors before retrying. Do not claim full-year coverage unless the report inventory and database coverage match.

## Access rules and provenance
MSE robots.txt is checked before retrieval. An unreadable robots file, disallow rule or refusal (401/403/429/5xx) is treated as blocked; do not work around it. Explicit User-Agent, bounded timeouts and rate limits are required. Raw reports and HTML are kept on the persistent runtime volume, not committed to GitHub. MSE report terms may restrict redistribution or commercial use.

## Model readiness
Training and predictions remain blocked until at least 252 genuine sessions are present. The UI continues to show market observations below that threshold. Never fill gaps with weekday assumptions, synthetic prices or forward-filled observations.

## Recovery
Back up the DuckDB file and archive directory together. If restoring, preserve the volume and provenance. Re-run an import safely; quote upserts are idempotent on (trade_date,ticker).
