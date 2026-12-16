import json

import pytest


def test_startup_runs_configured_2026_and_recent_2025_backfills_sequentially(monkeypatch, tmp_path):
    import mse_quant.api.main as api
    from mse_quant.ingestion import sessions

    calls = []

    def fake_run(year, db_path, apply, latest=None):
        calls.append((year, db_path, apply, latest))
        count = latest if latest is not None else 239
        return {
            "complete": True,
            "updated_at": "2026-12-16T12:00:00+00:00",
            "candidate_sessions": count,
            "written_count": count,
        }

    db_path = tmp_path / "mse.duckdb"
    monkeypatch.setattr(api, "DB_PATH", db_path)
    monkeypatch.setattr(api, "_backfill_thread", None)
    monkeypatch.setattr(sessions, "run", fake_run)
    monkeypatch.setenv("MSE_BACKFILL_2026_ON_START", "1")
    monkeypatch.setenv("MSE_BACKFILL_2025_LATEST", "13")

    api._launch_2026_backfill()
    thread = api._backfill_thread
    assert thread is not None
    thread.join(timeout=2)
    assert not thread.is_alive()

    assert calls == [
        (2026, str(db_path), True, None),
        (2025, str(db_path), True, 13),
    ]
    for year, latest, expected_count in ((2026, None, 239), (2025, 13, 13)):
        marker = tmp_path / f"mse-{year}-backfill-complete.json"
        saved = json.loads(marker.read_text())
        assert saved["complete"] is True
        assert saved["requested_latest"] == latest
        assert saved["candidate_sessions"] == expected_count
        assert saved["written_sessions"] == expected_count


def test_startup_skips_matching_completed_backfill_marker(monkeypatch, tmp_path):
    import mse_quant.api.main as api
    from mse_quant.ingestion import sessions

    calls = []
    marker = tmp_path / "mse-2025-backfill-complete.json"
    marker.write_text(json.dumps({"complete": True, "requested_latest": 13}))

    def fake_run(year, db_path, apply, latest=None):
        calls.append((year, latest))
        return {"complete": True, "updated_at": "2026-12-16T12:00:00+00:00",
                "candidate_sessions": latest, "written_count": latest}

    monkeypatch.setattr(api, "DB_PATH", tmp_path / "mse.duckdb")
    monkeypatch.setattr(api, "_backfill_thread", None)
    monkeypatch.setattr(sessions, "run", fake_run)
    monkeypatch.setenv("MSE_BACKFILL_2026_ON_START", "0")
    monkeypatch.setenv("MSE_BACKFILL_2025_LATEST", "13")

    api._launch_2026_backfill()
    thread = api._backfill_thread
    assert thread is not None
    thread.join(timeout=2)
    assert not thread.is_alive()
    assert calls == []
