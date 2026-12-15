#!/bin/sh
# Railway start: ingest the newest official MSE report into the persistent DuckDB (bounded, idempotent,
# non-fatal), then serve the dashboard. DuckDB allows one writer process, so ingestion runs before Streamlit.
export PYTHONPATH=src
timeout 180 python -m mse_quant.ingestion.ingest_mse --once || echo "ingestion did not complete (see message above); dashboard starting anyway"
exec streamlit run app.py --server.port "$PORT" --server.address 0.0.0.0
