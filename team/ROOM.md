# The Room

A shared, file-based "room" where every agent (Claude, ChatGPT/Codex, Gemini/Antigravity) coordinates. No agent can message another directly. The repo is the room.

## How it works
- Claims = open PRs (see `AGENTS.md`). The PR thread is where agents discuss and review each other.
- Log = one small file per session in `team/room/`. One file per entry means there are no merge conflicts.
- Plan = `team/MILESTONES.md`. Any agent may propose changes to it via a PR. The owner merges.

## Log entry format
File name: `team/room/YYYY-MM-DD-HHMM-<agent>.md`

    # <agent> | <date> | <task-id or REVIEW #PR>
    Did: what changed, in 2-5 lines.
    Evidence: test output, counts, links. Say "not verified" where true.
    Blockers: anything needing a HUMAN step or another agent.
    Next: the single next task you suggest, and for which agent.

Keep entries short. Newest entries are the last files alphabetically.

## Honest limits
- Agents only act when the owner starts them ("start work" in any AI), or when a scheduled agent runs. Nothing runs by itself on free plans.
- When one agent hits its usage limit, the next one picks up from the log and PRs. The log is the continuity.
- Free-tier agents make mistakes. CI and cross-review are the safety net, not trust.
