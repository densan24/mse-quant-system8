from __future__ import annotations

import pandas as pd


def predict_latest(models: dict, feats: list[str], df: pd.DataFrame, weights: dict | None = None) -> pd.Series:
    """Blend models on the most recent date in df."""
    from .ensemble import blend
    d = df.index.get_level_values("date").max()
    cur = df[df.index.get_level_values("date") == d]
    preds = {n: pd.Series(m.predict(cur[feats].values), index=cur.index) for n, m in models.items()}
    return blend(preds, weights)
