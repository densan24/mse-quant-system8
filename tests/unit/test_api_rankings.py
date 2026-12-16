from datetime import date, timedelta

from fastapi.testclient import TestClient

from mse_quant.data.database import connect, migrate


def test_rankings_reads_the_persisted_liquidity_column(monkeypatch, tmp_path):
    import mse_quant.api.main as api

    db_path = tmp_path / "mse.duckdb"
    monkeypatch.setattr(api, "DB_PATH", db_path)
    monkeypatch.setattr(api, "start_scheduler", lambda _db_path: None)
    monkeypatch.setattr(api, "stop_scheduler", lambda: None)
    monkeypatch.setattr(api, "_launch_2026_backfill", lambda: None)

    con = connect(db_path)
    try:
        migrate(con)
        first_day = date(2026, 1, 1)
        con.executemany(
            "INSERT INTO raw_daily_quotes(trade_date, ticker, close) VALUES (?, ?, ?)",
            [
                (first_day + timedelta(days=offset), "TEST", 100.0 + offset)
                for offset in range(252)
            ],
        )
        con.execute(
            "INSERT INTO model_predictions VALUES (?, ?, ?, ?, ?, ?)",
            [first_day + timedelta(days=251), "TEST", 0.12, 1_250_000.0, 1, "test-run"],
        )
    finally:
        con.close()

    with TestClient(api.app) as client:
        response = client.get("/api/rankings")

    assert response.status_code == 200
    payload = response.json()
    assert payload["model_ready"] is True
    assert payload["sessions"] == 252
    assert payload["items"] == [
        {
            "run_date": "2026-09-09T00:00:00.000",
            "ticker": "TEST",
            "predicted_excess_return": 0.12,
            "adv_mwk": 1_250_000.0,
            "risk_rank": 1,
        }
    ]
