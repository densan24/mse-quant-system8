"""Poll the live Railway API until the validated 252-session gate is met."""
from __future__ import annotations

import json
import time
from datetime import UTC, datetime

import httpx

BASE = "https://mse-quant-dashboard-production.up.railway.app"
TIMEOUT_SECONDS = 45 * 60
POLL_SECONDS = 20


def fetch(client: httpx.Client, path: str) -> dict:
    response = client.get(f"{BASE}{path}")
    response.raise_for_status()
    return response.json()


def written_count(state: dict) -> int:
    value = state.get("written_sessions")
    if isinstance(value, list):
        return len(value)
    if isinstance(value, int):
        return value
    return int(state.get("written_count", 0))


def compact(state: dict) -> dict:
    return {
        "status": state.get("status"),
        "complete": state.get("complete"),
        "candidate_sessions": state.get("candidate_sessions"),
        "processed_sessions": state.get("processed_sessions"),
        "validated_count": state.get("validated_count"),
        "failed_count": state.get("failed_count"),
        "written_count": written_count(state),
        "updated_at": state.get("updated_at"),
    }


def main() -> int:
    deadline = time.monotonic() + TIMEOUT_SECONDS
    last = {}
    with httpx.Client(timeout=20, follow_redirects=True) as client:
        while time.monotonic() < deadline:
            try:
                y2026 = fetch(client, "/api/backfill-status?year=2026")
                y2025 = fetch(client, "/api/backfill-status?year=2025")
                summary = fetch(client, "/api/summary")
                last = {
                    "checked_at": datetime.now(UTC).isoformat(),
                    "2026": compact(y2026),
                    "2025": compact(y2025),
                    "sessions": summary.get("sessions"),
                    "model": summary.get("model"),
                }
                print(json.dumps(last, default=str), flush=True)

                complete_2026 = bool(y2026.get("complete")) or y2026.get("status") == "complete"
                complete_2025 = bool(y2025.get("complete")) or y2025.get("status") == "complete"
                if (complete_2026 and complete_2025
                        and summary.get("sessions", 0) >= 252
                        and summary.get("model", {}).get("ready") is True
                        and written_count(y2026) >= y2026.get("candidate_sessions", 10**9)
                        and written_count(y2025) >= y2025.get("candidate_sessions", 10**9)):
                    print("SUCCESS: production has at least 252 distinct sessions and model gate is ready.")
                    return 0

                for year, state in ((2026, y2026), (2025, y2025)):
                    if (state.get("status") in {"partial", "failed"}
                            and state.get("processed_sessions") == state.get("candidate_sessions")):
                        print(f"ERROR: {year} backfill ended incomplete: {json.dumps(compact(state))}")
                        return 1
            except (httpx.HTTPError, ValueError) as exc:
                print(f"Waiting for Railway deployment/API: {type(exc).__name__}: {exc}", flush=True)
            time.sleep(POLL_SECONDS)

    print("ERROR: timed out waiting for 252 validated production sessions.")
    print(json.dumps(last, default=str))
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
