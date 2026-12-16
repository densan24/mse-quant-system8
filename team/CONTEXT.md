# CONTEXT (shared by all agents)

Project goal: a working MSE quant research and paper-trading system with real data, honest metrics and clear handover docs.

Owner preferences (apply to PR descriptions, comments and log entries):
- Casual, direct, efficient. Execute first, explain briefly. Keep it simple (KISS).
- Flag uncertainty explicitly. Use verified local data; say "not verified" when it is not.
- No unnecessary audience labels in output ("for beginners", etc.).
- Output should look purpose-built for this project, not generic template work.

Local grounding:
- Malawi Stock Exchange (MSE, MASI index), Reserve Bank of Malawi (RBM) data, figures in MWK.
- Times in Africa/Blantyre (CAT). The scheduler runs after market close.
- Academic and research use. Paper trading only.

Constraints:
- All agents are on free plans with limited quotas. Small PRs, clean stops, good log entries.
- Production (Railway) changes are done by the owner only.
- The verified production data gate is now met: the 16 Dec 2026 GitHub Actions production check returned 252 distinct sessions and `model.ready: true`. This does not mean walk-forward model validation, scheduler verification or paper-trading validation is complete.
