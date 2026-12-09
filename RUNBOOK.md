# Runbook
- **Install/start:** see README. Scheduler: `nohup python run_daily.py --schedule &` or cron/systemd calling `--once` at 16:45 CAT. Stop: kill the process.
- **Monitoring:** reports/mse_quant.log (JSON, secrets redacted); dashboard "Data & Model Health"; alerts via SMTP/Telegram env vars in .env.
- **Verify a source:** open the real page, copy the listing URL into config/data_sources.yaml, run one manual fetch with `mse_scraper.fetch`, parse with `mse_pdf_parser`, inspect rejected lines, then set `status: verified`.
- **Parser maintenance:** edit `row_regex` in config/mse_pdf_rules.yaml; re-run on archived PDFs in data/archive.
- **Record a corporate action:** `INSERT INTO corporate_actions(ex_date,ticker,action_type,adjustment_factor,cash_dividend,source) VALUES (...)`. factor multiplies prices before ex_date (2-for-1 split = 0.5).
- **Recovery:** copy data/database/mse.duckdb from backup; or delete it, run init_db.py and re-ingest from data/archive.
- **Reprocess history:** re-run parser over archived files; inserts are keyed on (date,ticker) so reruns are idempotent (use INSERT OR REPLACE).
