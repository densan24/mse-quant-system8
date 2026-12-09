"""Idempotent DB initialisation: python init_db.py [--db PATH]"""
import argparse
import os

from mse_quant.data.database import connect, migrate


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--db", default=os.getenv("MSE_DB_PATH", "data/database/mse.duckdb"))
    a = p.parse_args()
    con = connect(a.db)
    applied = migrate(con)
    print(f"DB {a.db}: applied migrations {applied or 'none (already current)'}")

if __name__ == "__main__":
    main()
