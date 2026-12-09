# PROJECT_STATUS
Last updated: 2026-12-09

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
