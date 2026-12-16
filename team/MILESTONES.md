# MILESTONES

Source of truth for the next work. Reconciled against `master` at commit `65f6b53c8f30bab1929eaba403caf59e93a188f0`, merged PRs #7 and #8, and the production verification workflow on 2026-12-16 13:00 CAT.

Task states: [ ] open, [~] claimed (an open PR exists for the task), [x] done (merged or verified with evidence). HUMAN = requires owner action. Never infer completion from a candidate count or a PR description alone.

## M0 - Parser recovery and old dashboard cleanup
- [x] M0.1 Repair parenthesized negatives and related historical MSE PDF parsing edge cases. Merged in PR #7. Evidence: PR #7 reports 78/78 previously failing 2026 reports and 14/14 recent 2025 reports passing the production parser and weighted-volume checks; parser regression tests were added.
- [ ] M0.2 HUMAN: Review open PR #1 against the merged React/Vite dashboard in PR #6. Confirm no unique functionality is lost, then close PR #1 as superseded or rebase only genuinely unique work. Do not merge the old Streamlit UI over the React app.

## M1 - Real historical data in production
- [x] M1.1 React/FastAPI application deployed on Railway. Evidence: the production 252-session verification workflow successfully queried the live production service after the 16 Dec deployment.
- [x] M1.2 One-time historical imports completed. Evidence from production verification: 2026 completion marker reports 239 written sessions; 2025 latest-session marker reports 13 written sessions. Imports are idempotent; no fabricated sessions.
- [x] M1.3 Verify production history and model data gate. Evidence: GitHub Actions run `49792143227` ("Verify production 252-session recovery") completed successfully on 2026-12-16. Its production check returned `sessions: 252`, `model.ready: true`, `minimum_sessions: 252`, with 239 written for 2026 and 13 written for 2025. The verification output also records that the completion markers predate the triggering deployment (`fresh_for_deployment: false`); do not describe them as freshly created by that deployment.
- [x] M1.4 Repair import/parser failures discovered in historical validation. Evidence: PR #7 documents 78/78 previously failed 2026 reports and 14/14 2025 reports passing after the parser fixes. Continue to log any new rejected or partial reports rather than silently dropping them.

## M2 - Daily pipeline works unattended
- [ ] M2.1 Verify the 17:30 Africa/Blantyre scheduler fires on a trading day and confirm the following day's audit timestamps and deduplication marker.
- [ ] M2.2 HUMAN: Configure and test the failure-alert path (`MSE_ALERT_WEBHOOK_URL` or another documented alert channel). Do not claim alert delivery until a real test is recorded.

## M3 - Model research (data gate is now met)
- [x] M3.1 Data gate: at least 252 validated genuine trading sessions in production DuckDB. Evidence: production verification run `49792143227` returned 252 distinct sessions and `model.ready: true`.
- [ ] M3.2 Walk-forward Ridge and LightGBM evaluation on eligible real history. Tests must prove no lookahead and no synthetic rows; record reproducible metrics and update `MODEL_CARD.md`. A ready data gate is not evidence that models have been trained or validated.

## M4 - Portfolio and paper trading
- [ ] M4.1 Verify the complete rankings-to-portfolio (CVXPY) to whole-share MWK blotter workflow against real eligible data, transaction costs and liquidity limits. Add/retain tests for infeasible constraints and cash/lot-size correctness.
- [ ] M4.2 Reproduce backtest analytics from a clean run with one documented command in `RUNBOOK.md`.
- [ ] M4.3 Verify paper-trading status displays only genuinely saved blotters and never demo observations.

## M5 - Handover and operations
- [ ] M5.1 Reconcile `RUNBOOK.md`, `ARCHITECTURE.md`, `MODEL_CARD.md` and `PROJECT_STATUS.md` with verified production behavior. A different agent must follow the runbook from a clean start.
- [ ] M5.2 Verify the 17:30 scheduler and alert configuration are documented with exact owner-only Railway steps.

## Evidence and update rules
- CI on current `master` commit `65f6b53c8f30bab1929eaba403caf59e93a188f0` completed successfully (latest push run #199; the 252-session production verification run #2 also succeeded).
- PR #7 and PR #8 are merged. PR #1 remains open and is not considered a blocker to the React dashboard's deployed operation; it is a cleanup decision for the owner.
- Update this file only through a PR. Do not mark a task done without evidence in a merged PR or a successful, inspectable production verification.
