from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class RiskProfile:
    name: str
    max_equity: float
    min_tbill_cash: float
    risk_aversion: float
    max_weight: float
    min_trading_days_per_week: float | None = None
    exit_volume_days: int | None = None
    sector_cap: float = 0.50

def load_profiles(path: str | Path = "config/risk_profiles.yaml") -> dict[str, RiskProfile]:
    d = yaml.safe_load(Path(path).read_text())
    cap = d.pop("sector_cap", 0.5)
    return {k: RiskProfile(name=k, sector_cap=cap, **v) for k, v in d.items()}
