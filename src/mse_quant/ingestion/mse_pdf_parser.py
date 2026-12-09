"""Rule-driven daily report parser. Rules live in config/mse_pdf_rules.yaml so layout changes need no code change.
Layout UNVERIFIED against real MSE PDFs."""
from __future__ import annotations

import re
from datetime import date
from pathlib import Path

import yaml


def load_rules(path: str | Path = "config/mse_pdf_rules.yaml") -> dict:
    return yaml.safe_load(Path(path).read_text())

def _num(s: str) -> float:
    return float(s.replace(",", ""))

def parse_lines(lines: list[str], trade_date: date, rules: dict) -> tuple[list[dict], list[str]]:
    rx = re.compile(rules["row_regex"])
    rows, rejected = [], []
    for ln in lines:
        m = rx.match(ln.strip())
        if not m:
            rejected.append(ln)  # kept for audit, never silently dropped
            continue
        g = m.groupdict()
        row = {"trade_date": trade_date, "ticker": g["ticker"]}
        for f in rules["numeric_fields"]:
            row[f] = _num(g[f])
        row["volume"] = int(row["volume"])
        rows.append(row)
    return rows, rejected

def extract_pdf_lines(pdf_path: str | Path) -> list[str]:
    import pdfplumber
    out: list[str] = []
    with pdfplumber.open(str(pdf_path)) as pdf:
        for page in pdf.pages:
            out += (page.extract_text() or "").splitlines()
    return out
