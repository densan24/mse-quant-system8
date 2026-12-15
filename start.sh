#!/bin/sh
set -eu
export PYTHONPATH=/app/src
export MSE_DB_PATH="${MSE_DB_PATH:-/data/mse.duckdb}"
exec uvicorn mse_quant.api.main:app --host 0.0.0.0 --port "${PORT:-8080}" --workers 1
