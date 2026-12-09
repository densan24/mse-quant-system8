# Model Card
- **Intended use:** ranking MSE counters by expected 20-day excess return vs MASI to inform (not execute) allocation.
- **Status:** NOT VALIDATED ON REAL DATA. No out-of-sample result exists. Do not describe the system as profitable.
- **Models:** Ridge (nested walk-forward alpha tuning) + shallow LightGBM (depth 2, 4 leaves, min leaf 30, lr 0.03), 50/50 z-blend; optional IC-weighted blend only with >=60 IC observations.
- **Validation design:** chronological walk-forward, 756-day window, 20-day purge and retrain interval. Metrics: Spearman IC, IC IR, top-minus-bottom quartile spread, rank stability, turnover, bull/bear (trailing 60d MASI sign) IC. Targets: IC>0, IC>0.05, spread>0, positive in both regimes; reported, never assumed.
- **Limitations:** tiny universe (cross-sections of roughly a dozen names), thin trading, stale prices, MASI is a price index, fundamentals availability dates must be point-in-time, execution fallback assumptions (50 bps slippage) are unverified, transaction costs unset until configured.
- **Risks:** overfitting, illiquidity (positions may not be exit-able), data-source layout changes, regime change.
- **Retrain triggers:** 20 trading days, schema/source change, or IC degradation. **Governance:** no live orders; paper trading >=30 days required; all cost and source assumptions recorded in config.
