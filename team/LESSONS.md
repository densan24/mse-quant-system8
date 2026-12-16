# LESSONS and SCORECARD

How the team improves. Rules for this file are in `AGENTS.md` ("Improvement loop").

## Scorecard (update when a PR merges; one line per PR)
| PR | Agent (author) | Reviewer | Review rounds | CI failures | Problems caught in review | Escaped to master |
|----|----------------|----------|---------------|-------------|---------------------------|-------------------|

Do not invent review-round or defect counts when the PR record does not establish them.

Retro trigger: every 5 merged PRs. The repository had at least five merged PRs before this setup; the next retro should inspect the merged history and record evidence rather than assume a clean scorecard.

## Lessons (newest first)

### 2026-12-16 | Agent-team setup | ChatGPT/Codex
Problem: The initial milestone draft reflected an earlier repository snapshot: it still treated PR #7 as open and production history as pending, even though PRs #7 and #8 had merged and the production verification workflow had passed.
How found: Compared the current `master` commit, complete PR history, current CI run and the actual production-verification job log.
Prevention: Refresh milestone status from current GitHub state and inspect the production workflow output before marking data/deployment tasks open or complete. Distinguish a successful 252-session gate from later model-validation and operations work.
