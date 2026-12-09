"""Configurable cost model. No default rates: they must be supplied and marked verified or not."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


class CostConfigError(RuntimeError):
    pass

@dataclass(frozen=True)
class CostSchedule:
    brokerage_rate: float
    mse_levy_rate: float
    stamp_duty_rate: float
    other_rate: float
    min_fee_mwk: float = 0.0
    source: str = "user-supplied"
    verified: bool = False

    @property
    def one_way_rate(self) -> float:
        return self.brokerage_rate + self.mse_levy_rate + self.stamp_duty_rate + self.other_rate

    def cost(self, trade_value_mwk: float) -> float:
        if trade_value_mwk < 0:
            raise ValueError("trade value must be >= 0")
        if trade_value_mwk == 0:
            return 0.0
        return max(trade_value_mwk * self.one_way_rate, self.min_fee_mwk)

def load_schedule(path: str | Path = "config/transaction_costs.yaml") -> CostSchedule:
    d = yaml.safe_load(Path(path).read_text())
    req = ["brokerage_rate", "mse_levy_rate", "stamp_duty_rate", "other_rate"]
    missing = [k for k in req if d.get(k) is None]
    if missing:
        raise CostConfigError(f"transaction cost rates not configured: {missing}. Fill config/transaction_costs.yaml "
                              "from your broker's schedule and MSE/regulator fee notices; do not guess.")
    return CostSchedule(**{k: d[k] for k in d if k in CostSchedule.__dataclass_fields__})
