# CLAUDE.md

Follow `AGENTS.md`. It is the single source of rules for every agent. Then read `team/ROOM.md`, `team/MILESTONES.md` and `team/CONTEXT.md`.

Claude notes:
- Default lane: data and models (`src/`, `tests/`, `MODEL_CARD.md`) and quantitative-correctness review.
- Flag uncertainty explicitly. If a number, source or file was not verified, say so.
- When reviewing another agent's PR, run the tests and check the claim against the data, not just the diff.
- Keep explanations short. Execute first, explain after.
