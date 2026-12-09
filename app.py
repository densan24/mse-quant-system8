"""streamlit run app.py  -- every view reads the real DuckDB; empty DB shows explicit 'no data' states."""
import os

import pandas as pd
import streamlit as st

from mse_quant import pipeline
from mse_quant.data.backfill import coverage_report
from mse_quant.data.database import connect, migrate
from mse_quant.data.validation import validate_quotes
from mse_quant.ingestion.source_registry import load_sources
from mse_quant.monitoring import health_checks as H
from mse_quant.monitoring import paper_trading as PT
from mse_quant.portfolio.optimizer import OptimizationError
from mse_quant.portfolio.risk_profiles import load_profiles
from mse_quant.portfolio.transaction_costs import CostConfigError, load_schedule
from mse_quant.utils.export import to_csv_bytes, to_pdf_bytes

st.set_page_config(page_title="MSE Quant", layout="wide")
con = connect(os.getenv("MSE_DB_PATH", "data/database/mse.duckdb")); migrate(con)

@st.cache_data(ttl=60)
def quotes(): return con.execute("SELECT * FROM raw_daily_quotes ORDER BY trade_date").df()

def nodata(what): st.info(f"No {what} in the database yet. Run ingestion (see RUNBOOK.md); nothing is simulated here.")

page = st.sidebar.radio("Page", ["Overview", "Market Data", "Quantitative Rankings", "Portfolio Construction", "Order Blotter",
                                 "Backtest Analytics", "Data & Model Health", "Exports"])
q = quotes()
exports: dict[str, pd.DataFrame] = st.session_state.setdefault("exports", {})

if page == "Overview":
    cov = coverage_report(con)
    st.header("Overview")
    if cov["quotes"]: st.json(cov["quotes"])
    else: nodata("market data")
    st.write("Model:", H.model_health(con)); st.write("Paper trading:", PT.status(con, "default"))
    if not q.empty:
        iss = validate_quotes(q); st.write(f"{len(iss)} data-quality items")
        if iss: st.dataframe(pd.DataFrame(iss))
elif page == "Market Data":
    st.header("Market Data")
    if q.empty: nodata("quotes")
    else:
        t = st.multiselect("Counters", sorted(q.ticker.unique()), default=sorted(q.ticker.unique())[:3])
        st.line_chart(q[q.ticker.isin(t)].pivot(index="trade_date", columns="ticker", values="close"))
        st.bar_chart(q[q.ticker.isin(t)].pivot(index="trade_date", columns="ticker", values="volume"))
    masi = con.execute("SELECT * FROM masi_index ORDER BY index_date").df()
    st.line_chart(masi.set_index("index_date")["masi"]) if not masi.empty else nodata("MASI history")
    mac = con.execute("SELECT * FROM macro_indicators ORDER BY date").df()
    st.dataframe(mac) if not mac.empty else nodata("macro indicators")
    st.json(coverage_report(con)["by_counter"])
elif page == "Quantitative Rankings":
    st.header("Rankings")
    p = con.execute("SELECT * FROM model_predictions ORDER BY run_date DESC, risk_rank").df()
    if p.empty: nodata("predictions")
    else:
        last = p[p.run_date == p.run_date.max()]; st.dataframe(last); exports["Model rankings"] = last
        st.caption("Scores are cross-sectional z-scores of an ensemble (Ridge+LightGBM); see MODEL_CARD.md for validation status.")
elif page in ("Portfolio Construction", "Order Blotter"):
    st.header(page)
    profs = load_profiles()
    name = st.selectbox("Risk profile", list(profs)); cap_in = st.number_input("Investable capital (MWK)", 500_000, 500_000_000, 5_000_000, 100_000)
    st.caption("Existing holdings (ticker, shares):")
    h_df = st.data_editor(pd.DataFrame({"ticker": pd.Series(dtype=str), "shares": pd.Series(dtype=int)}), num_rows="dynamic")
    cash = st.number_input("Cash on hand (MWK)", 0.0, 1e12, float(cap_in))
    adv_frac = st.slider("Max fraction of ADV per position", 0.05, 0.5, 0.20)
    scale = st.number_input("Alpha scale (20d return per z-score; assumption)", 0.001, 0.2, 0.02)
    if st.button("Construct portfolio"):
        try:
            panels = pipeline.load_panels(con)
            if panels is None: raise RuntimeError("no panel data (need quotes and MASI history)")
            preds_df = con.execute("SELECT ticker, predicted_excess_return FROM model_predictions WHERE run_date=(SELECT max(run_date) FROM model_predictions)").df()
            if preds_df.empty: raise RuntimeError("no predictions; train and predict first")
            hold = {r.ticker: int(r.shares) for r in h_df.dropna().itertuples()}
            res, blot, cov = pipeline.construct(con, panels, preds_df.set_index("ticker").predicted_excess_return, profs[name], cap_in,
                                                hold, cash, load_schedule(), scale, adv_frac)
            st.session_state["result"] = (res, blot, cov)
        except (OptimizationError, CostConfigError, RuntimeError, ValueError) as e:
            st.error(f"{type(e).__name__}: {e}")
    if "result" in st.session_state:
        res, blot, cov = st.session_state["result"]
        if page == "Portfolio Construction":
            w = res.weights.rename("target_weight").reset_index(); st.dataframe(w); exports["Portfolio allocation"] = w
            st.write(f"T-Bill target weight (separate instrument, not cash): {res.tbill_cash_weight:.1%}")
            st.write({"excluded_from_covariance": cov.excluded, "notes": cov.notes + res.warnings})
        else:
            st.dataframe(blot.orders); exports["Order blotter"] = blot.orders
            st.write({"residual_cash": blot.residual_cash, "tbill_target_mwk": blot.tbill_target_mwk, "costs": blot.total_costs})
            for w in blot.warnings: st.warning(w)
elif page == "Backtest Analytics":
    st.header("Backtest Analytics")
    b = con.execute("SELECT * FROM backtest_results ORDER BY run_ts DESC").df()
    if b.empty: nodata("stored backtest results (none run on real data yet)")
    else: st.dataframe(b); exports["Backtest report"] = b
elif page == "Data & Model Health":
    st.header("Health")
    st.write("Database", H.db_health(con)); st.write("Freshness", H.data_freshness(con))
    st.write("Scrapers", H.scraper_health(load_sources())); st.write("Model", H.model_health(con))
    st.dataframe(con.execute("SELECT * FROM ingestion_audit_log ORDER BY fetched_at DESC LIMIT 50").df())
else:
    st.header("Exports")
    if not exports: st.info("Generate rankings / a portfolio / a blotter first.")
    for k, df in exports.items():
        c1, c2 = st.columns(2)
        c1.download_button(f"{k} CSV", to_csv_bytes(df), f"{k.replace(' ', '_')}.csv")
        c2.download_button(f"{k} PDF", to_pdf_bytes(df, k), f"{k.replace(' ', '_')}.pdf")
