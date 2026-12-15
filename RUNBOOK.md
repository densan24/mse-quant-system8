# Runbook
- **Install/start:** see README. Scheduler: `nohup python run_daily.py --schedule &` or cron/systemd calling `--once` at 16:45 CAT. Stop: kill the process.
- **Monitoring:** reports/mse_quant.log (JSON, secrets redacted); dashboard "Data & Model Health"; alerts via SMTP/Telegram env vars in .env.
- **Verify a source:** open the real page, copy the listing URL into config/data_sources.yaml, run one manual fetch with `mse_scraper.fetch`, parse with `mse_pdf_parser`, inspect rejected lines, then set `status: verified`.
- **Parser maintenance:** edit `row_regex` in config/mse_pdf_rules.yaml; re-run on archived PDFs in data/archive.
- **Record a corporate action:** `INSERT INTO corporate_actions(ex_date,ticker,action_type,adjustment_factor,cash_dividend,source) VALUES (...)`. factor multiplies prices before ex_date (2-for-1 split = 0.5).
- **Recovery:** copy data/database/mse.duckdb from backup; or delete it, run init_db.py and re-ingest from data/archive.
- **Reprocess history:** re-run parser over archived files; inserts are keyed on (date,ticker) so reruns are idempotent (use INSERT OR REPLACE).

## MSE mainboard retrieval (HTML)
Source: https://mse.co.mw/market/mainboard. Command (writes the DuckDB, so run it only while the dashboard process is not holding the file, i.e. at container start as `start.sh` does):

    PYTHONPATH=src python -m mse_quant.ingestion.mse_mainboard --once --db /data/mse.duckdb

- robots.txt is read first; a read failure, 401/403/429/5xx, or a Disallow rule means status `blocked` in `ingestion_audit_log`. Nothing is retried or worked around.
- Explicit User-Agent, 15 s timeout, 3 s rate limit. Raw HTML is archived under `<db dir>/archive/mainboard/` (runtime volume, never committed) with its SHA-256 in the audit row.
- The trade date is the board's own "Stats as at DD/MM/YYYY". All 17 counters in `EXPECTED_SYMBOLS` must be present with numeric values, otherwise nothing is written (`failed`). If MSE lists a new counter, review and edit `EXPECTED_SYMBOLS`.
- Writes merge NULL-safely: a NULL never replaces a stored value. The HTML supplies open, close, volume, turnover; the PDF (`ingest_mse`) supplies high/low and MASI/DSI/FSI. The board has no high/low.
- A board fetched while the market is open is intraday; the audit message records `market_status`, and a later retrieval for the same date corrects it.

### Operator backfill from dated snapshots
Not run automatically. Copy the `mainboard-*.html` snapshots from `densan24/full-source/data/raw` to a temp directory on the machine (do not commit them), then:

    python -m mse_quant.ingestion.mse_mainboard --backfill-dir /tmp/snaps --db /data/mse.duckdb          # dry run: validates date + 17 symbols
    python -m mse_quant.ingestion.mse_mainboard --backfill-dir /tmp/snaps --db /data/mse.duckdb --apply  # writes, archives, audits

Files failing validation are reported as `rejected` and skipped. Stop the dashboard (DuckDB allows one writer process) before `--apply`.

## Dashboard data states
Overview and Market Data show: empty, blocked (latest retrieval blocked/failed), stale (newest session older than 4 days), model gate (fewer than 252 genuine sessions). Source: `mse_quant/data/status.py`.
