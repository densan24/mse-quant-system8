from __future__ import annotations

from pathlib import Path

import yaml


def load_sources(path: str | Path = "config/data_sources.yaml") -> dict:
    return yaml.safe_load(Path(path).read_text())["sources"]

def require_verified(name: str, sources: dict) -> dict:
    s = sources[name]
    if s.get("status") != "verified" or not s.get("listing_url"):
        raise RuntimeError(f"source '{name}' is not verified/configured (status={s.get('status')}); see RUNBOOK")
    return s
