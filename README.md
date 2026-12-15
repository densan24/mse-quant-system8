# MSE Quant System

Quantitative prediction and portfolio construction for the Malawi Stock Exchange. Research/decision-support only: it never places orders.

**Honest status:** all code paths are implemented and tested on SYNTHETIC test data only. No live MSE/RBM source has been verified (build sandbox had no access), no real data is loaded, and no model performance on real data exists. See PROJECT_STATUS.md.

## Install
```
python3.11+ -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt && pip install -e .   # or: export PYTHONPATH=src
cp .env.example .env
```
## Initialise DB
`python init_db.py` (idempotent; DuckDB at data/database/mse.duckdb)
## Configure (required before real use)
1. `config/data_sources.yaml`: set `listing_url` for each source after confirming it in a browser, check robots/terms, then `status: verified` only after a live fetch+parse works.
2. `config/mse_pdf_rules.yaml`: adjust `row_regex` to the real daily PDF layout.
3. `config/transaction_costs.yaml`: fill brokerage / MSE levy / stamp duty rates from official schedules. Left null on purpose: the blotter refuses to run until set.
4. Insert known corporate actions into `corporate_actions` (see RUNBOOK).
## Run
- Dashboard: `streamlit run app.py`
- Daily job once: `python run_daily.py --once`; scheduler (16:45 Africa/Blantyre, configurable): `python run_daily.py --schedule`
- Tests: `PYTHONPATH=src pytest -q`
## Workflow
ingest -> validate -> DuckDB -> features (`features/pipeline.py`) -> walk-forward eval (`models/validation.py`) -> train/predict (`pipeline.py`) -> optimize (`portfolio/optimizer.py`) -> blotter -> paper trading (`monitoring/paper_trading.py`).
## Troubleshooting
- "source not verified": expected until configured. - "transaction cost rates not configured": fill the YAML. - `OptimizationError`: constraints infeasible; nothing is substituted.

## Data sources
Quotes come from the official MSE mainboard HTML (`mse_quant.ingestion.mse_mainboard`) and the daily PDF report (`ingest_mse`, high/low and MASI/DSI/FSI). Both merge NULL-safely into DuckDB. See RUNBOOK.md for commands, robots handling and the operator-only snapshot backfill. The dashboard shows only stored rows; the 252-session model gate is unchanged.
