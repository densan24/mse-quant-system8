# PROJECT_STATUS
Last updated: 2026-12-15

## Environment findings
- Python 3.12.3. Build sandbox network is blocked to mse.co.mw and rbm.mw (curl returned no response), so NO scraper has been tested against a live source.
- data_sources.yaml lists base domains only; deep URLs intentionally left null until verified locally.

## Phases (last updated 2026-12-09)
| Phase | Status |
|---|---|
| 1 Architecture | Done |
| 2 DB + ingestion | DB, migrations, validation, corp actions, stale handling, archiver, rules-driven parser implemented + tested. Live MSE/RBM ingestion, RBM scraper, historical backfill: BLOCKED (sources unverified) |
| 3 Features | Implemented; leakage/temporal tests pass (synthetic) |
| 4 Models | Ridge, LightGBM, ensemble, nested walk-forward, metrics implemented; NOT run on real data |
| 5 Portfolio | Covariance, CVXPY optimizer, blotter implemented; cost rates intentionally unset (blocks blotter until configured) |
| 6 Backtest | Engine + metrics implemented; no real-data run |
| 7 Dashboard | 8 pages implemented; smoke-tested on empty DB |
| 8 Tests | 38 pass; ruff clean; bandit run. Stress tests partial (size extremes, infeasible, zero counters, suspension, tiny trades, negative alpha); extreme-covariance and mypy not done |
| 9 Daily automation | run_daily.py + scheduler + alerts implemented; verified only on empty DB |
| 10 Paper trading | Recording + status implemented; period NOT elapsed, cannot be marked complete |
| 11 Docs | README, ARCHITECTURE, RUNBOOK, MODEL_CARD written |

## Blockers
1. MSE/RBM unreachable from sandbox: verify URLs and parsers locally.
2. Transaction costs, fundamentals, corporate actions, MASI/macro history must be loaded from real sources.
3. No model validation results exist.

## 2026-12-15 update: mainboard retriever and UI
- Added `ingestion/mse_mainboard.py` (robots fail-closed, UA, timeout, rate limit, HTML archive + SHA-256, board date, 17-symbol gate, audit) and NULL-safe merges (`data/merge.py`). 75 tests pass, ruff clean. Parser also checked against the live page (17 rows, 2026-12-14) in a scratch DB; not yet run against the production volume.
- Fixed Overview: it read `rows`/`latest_date` keys that did not exist, so it showed 0 and a dash. It now reads `data/status.quote_summary` from the DB. Market Data shows real rows, trading dates and source status with a single session.
- Dashboard remains Streamlit (no React/Vite). Applied the visual language from `full-source/src/index.css`: warm cream surfaces, off-white cards, forest-green brand/accent, olive-muted text, subtle parchment borders, and responsive card sizing. Navigation remains horizontal; data and research semantics are unchanged.
- Not done: the `full-source/data/raw` snapshot backfill (repo inaccessible; operator command is ready, see RUNBOOK). No scheduler: DuckDB has a single writer, and the dashboard process holds the file. Next step: a separate scheduled Railway job is unsafe on the shared volume; instead add an in-process loop in the Streamlit app that closes the connection around the nightly write, or move writes to a single ingestion service with the dashboard opening the DB read-only.
