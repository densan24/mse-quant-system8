from __future__ import annotations

import math


def target_shares(weights: dict[str, float], prices: dict[str, float], capital: float) -> dict[str, int]:
    """Whole shares, floored (never rounds up past the target)."""
    return {t: int(math.floor(w * capital / prices[t])) if prices.get(t, 0) > 0 else 0 for t, w in weights.items()}
