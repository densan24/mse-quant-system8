# PROJECT_STATUS
Last updated: 2026-12-09

## Environment findings
- Python 3.12.3. Build sandbox network is blocked to mse.co.mw and rbm.mw (curl returned no response), so NO scraper has been tested against a live source.
- data_sources.yaml lists base domains only; deep URLs intentionally left null until verified locally.

## Phases
| Phase | Status |
|---|---|
| 1 Architecture | Done (scaffold, config, pyproject) |
| 2 DB + ingestion | DB/migrations, schemas, validation, corporate actions, stale-price handling, archiver, rules-driven PDF parser: implemented + unit tested. RBM scraper, live MSE ingestion, backfill: BLOCKED (no verified source access) |
| 3 Features | Not started |
| 4 Models | Not started |
| 5 Portfolio | Not started |
| 6 Backtest | Not started |
| 7 Dashboard | Not started |
| 8 Tests/quality | Phase 2 tests only |
| 9 Daily automation | Not started |
| 10 Paper trading | Not started (cannot be marked complete until 30-60 days elapse) |
| 11 Docs | Not started |

## Blockers
1. No access to MSE/RBM from sandbox: run ingestion locally, confirm URLs, set status: verified.
2. No real data => models cannot be trained on genuine data yet; no performance claims made.
