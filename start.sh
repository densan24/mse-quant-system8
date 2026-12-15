#!/bin/sh
# Ingest the newest official MSE report into the persistent DuckDB, then verify the committed rows.
export PYTHONPATH=src
timeout 120 python -m mse_quant.ingestion.mse_mainboard --once || echo "mainboard retrieval did not complete (see message above)"
timeout 180 python -m mse_quant.ingestion.ingest_mse --once || echo "PDF ingestion did not complete (see message above); dashboard starting anyway"
python - <<'PY'
import json, os
import duckdb

path = os.environ.get("MSE_DB_PATH", "/data/mse.duckdb")
con = duckdb.connect(path, read_only=True)
quotes = con.execute("""
    SELECT count(*) AS rows, count(DISTINCT trade_date) AS sessions,
           max(trade_date) AS latest_date
    FROM raw_daily_quotes
""").fetchone()
tickers = [r[0] for r in con.execute(
    "SELECT DISTINCT ticker FROM raw_daily_quotes ORDER BY ticker"
).fetchall()]
indices = con.execute("""
    SELECT count(*), max(index_date) FROM masi_index
""").fetchone()
latest_index = con.execute("""
    SELECT index_date, masi, dsi, fsi FROM masi_index
    ORDER BY index_date DESC LIMIT 1
""").fetchone()
audit = con.execute("""
    SELECT source, url, extraction_status, rows_parsed, sha256, fetched_at
    FROM ingestion_audit_log ORDER BY fetched_at DESC LIMIT 1
""").fetchone()
print("MSE_PRODUCTION_DB_READBACK=" + json.dumps({
    "database": path,
    "quotes": {"rows": quotes[0], "sessions": quotes[1], "latest_date": str(quotes[2]) if quotes[2] else None},
    "tickers": tickers,
    "indices": {"rows": indices[0], "latest_date": str(indices[1]) if indices[1] else None,
                "latest_values": list(latest_index) if latest_index else None},
    "latest_audit": list(audit) if audit else None,
}, default=str))
con.close()
PY
exec streamlit run app.py --server.port "$PORT" --server.address 0.0.0.0
