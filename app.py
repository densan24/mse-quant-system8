"""Streamlit dashboard for the MSE Quant research and portfolio decision-support system.

Every view reads the configured DuckDB database. Empty databases show explicit no-data
states; the dashboard never invents or simulates market observations.
"""
from __future__ import annotations

import os
from datetime import date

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


st.set_page_config(
    page_title="MSE Quant | Investment Research",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="expanded",
)

# A restrained terminal-inspired theme, while retaining native Streamlit controls.
st.markdown(
    """
    <style>
      @import url('https://fonts.googleapis.com/css2?family=DM+Sans:wght@400;500;600;700&family=IBM+Plex+Mono:wght@400;500;600&display=swap');
      html, body, [class*="css"] { font-family: 'DM Sans', sans-serif; }
      .stApp { background: #f5f7fa; }
      [data-testid="stSidebar"] { background: #101b2b; }
      [data-testid="stSidebar"] * { color: #e8eef6 !important; }
      [data-testid="stSidebar"] [data-testid="stRadio"] label { padding: .35rem .15rem; }
      .block-container { padding-top: 1.7rem; padding-bottom: 3rem; max-width: 1500px; }
      .hero { background: linear-gradient(115deg,#14243a,#203d59); color: white;
              padding: 1.35rem 1.6rem; border-radius: 15px; margin-bottom: 1.25rem; }
      .hero-kicker { color:#a9c5dc; text-transform:uppercase; letter-spacing:.13em;
                     font-size:.7rem; font-weight:700; }
      .hero h1 { color:white; margin:.25rem 0 .2rem 0; font-size:1.75rem; }
      .hero p { color:#c5d5e3; margin:0; font-size:.92rem; }
      .section-note { color:#627184; font-size:.88rem; margin-top:-.5rem; }
      div[data-testid="stMetric"] { background:white; border:1px solid #e4eaf0;
          padding: .85rem 1rem; border-radius:12px; box-shadow:0 2px 8px #172b4208; }
      div[data-testid="stMetricLabel"] { color:#68788a; }
      div[data-testid="stMetricValue"] { color:#172b42; font-family:'IBM Plex Mono',monospace; }
      div[data-testid="stDataFrame"] { border:1px solid #e4eaf0; border-radius:10px; overflow:hidden; }
      .status-pill { display:inline-block; border-radius:20px; padding:.25rem .65rem;
          background:#e9f4ee; color:#246344; font-size:.75rem; font-weight:700; }
      .muted { color:#738195; font-size:.82rem; }
      hr { border-color:#e3e9ef; }
    </style>
    """,
    unsafe_allow_html=True,
)

DB_PATH = os.getenv("MSE_DB_PATH", "data/database/mse.duckdb")
con = connect(DB_PATH)
migrate(con)


@st.cache_data(ttl=60, show_spinner=False)
def load_quotes(db_path: str) -> pd.DataFrame:
    # Open a short-lived connection inside the cached function so cache refreshes
    # do not retain a stale connection object.
    db = connect(db_path)
    try:
        return db.execute(
            "SELECT * FROM raw_daily_quotes ORDER BY trade_date, ticker"
        ).df()
    finally:
        db.close()


def no_data(what: str) -> None:
    st.info(
        f"No {what} are available in this database yet. "
        "Follow RUNBOOK.md to configure and run ingestion. No sample market data is substituted."
    )


def section(title: str, description: str | None = None) -> None:
    st.subheader(title)
    if description:
        st.markdown(f'<p class="section-note">{description}</p>', unsafe_allow_html=True)


def safe_count(table: str) -> int:
    # Table names are fixed constants at call sites, never user input.
    return int(con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])


def money(value: float) -> str:
    return f"MWK {value:,.0f}"


with st.sidebar:
    st.markdown("## 📈 MSE QUANT")
    st.caption("MARKET RESEARCH • RISK • PORTFOLIO")
    st.divider()
    page = st.radio(
        "WORKSPACE",
        [
            "Overview",
            "Market Data",
            "Quantitative Rankings",
            "Portfolio Construction",
            "Order Blotter",
            "Backtest Analytics",
            "Data & Model Health",
            "Exports",
        ],
        label_visibility="visible",
    )
    st.divider()
    st.caption("DATABASE")
    st.markdown(f"`{DB_PATH}`")
    st.caption("All outputs are research / decision-support only. No orders are placed.")

q = load_quotes(DB_PATH)
exports: dict[str, pd.DataFrame] = st.session_state.setdefault("exports", {})

st.markdown(
    f"""
    <div class="hero">
      <div class="hero-kicker">Malawi Stock Exchange • Quantitative Research Platform</div>
      <h1>{page}</h1>
      <p>Evidence-led market monitoring, quantitative signals and portfolio decision support.</p>
    </div>
    """,
    unsafe_allow_html=True,
)

if page == "Overview":
    coverage = coverage_report(con)
    n_tickers = int(q["ticker"].nunique()) if not q.empty else 0
    latest_date = str(pd.to_datetime(q["trade_date"]).max().date()) if not q.empty else "—"
    pred_count = safe_count("model_predictions")
    masi_count = safe_count("masi_index")

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Quote observations", f"{len(q):,}")
    k2.metric("Listed counters", f"{n_tickers:,}")
    k3.metric("Latest quote date", latest_date)
    k4.metric("Stored predictions", f"{pred_count:,}")

    st.markdown("")
    left, right = st.columns([1.45, 1])
    with left:
        section("Market coverage", "A quick view of the data currently stored in the local database.")
        if q.empty:
            no_data("market quotes")
        else:
            latest = q.sort_values("trade_date").groupby("ticker", as_index=False).tail(1)
            latest = latest[["ticker", "trade_date", "close", "volume", "turnover_mwk"]]
            st.dataframe(latest.sort_values("ticker"), use_container_width=True, hide_index=True)
    with right:
        section("System snapshot")
        st.metric("MASI observations", f"{masi_count:,}")
        st.metric("Model status", str(H.model_health(con)))
        st.metric("Paper-trading status", str(PT.status(con, "default")))
        st.caption("Coverage summary")
        st.json(coverage.get("quotes", {}) if coverage.get("quotes") else {"status": "No quote coverage yet"})

    section("Data quality")
    if q.empty:
        no_data("data-quality observations")
    else:
        issues = validate_quotes(q)
        st.metric("Data-quality findings", len(issues))
        if issues:
            st.dataframe(pd.DataFrame(issues), use_container_width=True, hide_index=True)
        else:
            st.success("No validation issues found in the loaded quote set.")

elif page == "Market Data":
    section("Price and liquidity history", "Explore observed market data. Charts remain empty until verified source data is ingested.")
    if q.empty:
        no_data("quotes")
    else:
        tickers = sorted(q.ticker.dropna().unique().tolist())
        selected = st.multiselect("Counters", tickers, default=tickers[: min(4, len(tickers))])
        view = q[q.ticker.isin(selected)].copy()
        if not view.empty:
            view["trade_date"] = pd.to_datetime(view["trade_date"])
            st.markdown("**Closing prices**")
            st.line_chart(view.pivot(index="trade_date", columns="ticker", values="close"))
            st.markdown("**Trading volume**")
            st.bar_chart(view.pivot(index="trade_date", columns="ticker", values="volume"))
            st.dataframe(view.sort_values("trade_date", ascending=False), use_container_width=True, hide_index=True)
        else:
            st.warning("Select at least one counter to display its history.")

    c1, c2 = st.columns(2)
    with c1:
        section("MASI history")
        masi = con.execute("SELECT * FROM masi_index ORDER BY index_date").df()
        if masi.empty:
            no_data("MASI observations")
        else:
            masi["index_date"] = pd.to_datetime(masi["index_date"])
            st.line_chart(masi.set_index("index_date")[["masi"]])
            st.dataframe(masi.tail(20), use_container_width=True, hide_index=True)
    with c2:
        section("Macroeconomic indicators")
        macro = con.execute("SELECT * FROM macro_indicators ORDER BY date DESC").df()
        if macro.empty:
            no_data("macro indicators")
        else:
            st.dataframe(macro, use_container_width=True, hide_index=True)
    with st.expander("Counter coverage details"):
        st.json(coverage_report(con).get("by_counter", {}))

elif page == "Quantitative Rankings":
    section("Latest model signals", "Cross-sectional ensemble scores. A ranking is not a guaranteed return forecast.")
    predictions = con.execute(
        "SELECT * FROM model_predictions ORDER BY run_date DESC, risk_rank"
    ).df()
    if predictions.empty:
        no_data("model predictions")
    else:
        run_date = predictions["run_date"].max()
        latest = predictions[predictions.run_date == run_date].copy()
        a, b, c = st.columns(3)
        a.metric("Signal date", str(run_date))
        b.metric("Counters ranked", len(latest))
        c.metric("Top-ranked counter", str(latest.sort_values("risk_rank").iloc[0]["ticker"]))
        st.dataframe(latest.sort_values("risk_rank"), use_container_width=True, hide_index=True)
        exports["Model rankings"] = latest
        st.caption(
            "Scores are cross-sectional z-scores from the Ridge + LightGBM ensemble. "
            "Review MODEL_CARD.md for validation limitations; no real-data performance is currently established."
        )

elif page in ("Portfolio Construction", "Order Blotter"):
    section(
        "Portfolio workspace",
        "Build a constrained research allocation from stored predictions and observed liquidity. "
        "The blotter is an estimate only and does not transmit orders.",
    )
    profiles = load_profiles()
    if not profiles:
        st.error("No risk profiles are configured. Check config/risk_profiles.yaml.")
    else:
        col1, col2 = st.columns(2)
        with col1:
            profile_name = st.selectbox("Risk profile", list(profiles))
            capital = st.number_input(
                "Investable capital (MWK)", min_value=500_000, max_value=500_000_000,
                value=5_000_000, step=100_000,
            )
            cash = st.number_input("Cash on hand (MWK)", min_value=0.0, value=float(capital), step=100_000.0)
        with col2:
            adv_fraction = st.slider("Maximum fraction of ADV per position", 0.05, 0.50, 0.20, 0.05)
            alpha_scale = st.number_input(
                "Alpha scale (20-day return per z-score; assumption)",
                min_value=0.001, max_value=0.20, value=0.02, step=0.001, format="%.3f",
            )
            st.caption("Alpha scale is a configurable modelling assumption, not an observed market statistic.")

        st.markdown("**Existing holdings**")
        holdings_df = st.data_editor(
            pd.DataFrame({"ticker": pd.Series(dtype="str"), "shares": pd.Series(dtype="int64")}),
            num_rows="dynamic", use_container_width=True, key="holdings_editor",
            column_config={
                "ticker": st.column_config.TextColumn("Ticker", help="MSE counter code"),
                "shares": st.column_config.NumberColumn("Shares", min_value=0, step=1),
            },
        )
        if st.button("Construct portfolio", type="primary", use_container_width=True):
            try:
                panels = pipeline.load_panels(con)
                if panels is None:
                    raise RuntimeError("No usable panel data. Quotes and MASI history are required.")
                pred_df = con.execute(
                    """SELECT ticker, predicted_excess_return FROM model_predictions
                       WHERE run_date=(SELECT MAX(run_date) FROM model_predictions)"""
                ).df()
                if pred_df.empty:
                    raise RuntimeError("No predictions are stored. Train and predict before constructing a portfolio.")
                holdings = {
                    str(row.ticker): int(row.shares)
                    for row in holdings_df.dropna(subset=["ticker", "shares"]).itertuples()
                }
                result, blotter, covariance = pipeline.construct(
                    con, panels, pred_df.set_index("ticker").predicted_excess_return,
                    profiles[profile_name], float(capital), holdings, float(cash),
                    load_schedule(), float(alpha_scale), float(adv_fraction),
                )
                st.session_state["portfolio_result"] = (result, blotter, covariance)
                st.success("Portfolio optimisation completed.")
            except (OptimizationError, CostConfigError, RuntimeError, ValueError) as exc:
                st.error(f"{type(exc).__name__}: {exc}")

    if "portfolio_result" in st.session_state:
        result, blotter, covariance = st.session_state["portfolio_result"]
        st.divider()
        if page == "Portfolio Construction":
            section("Target allocation")
            weights = result.weights.rename("target_weight").reset_index()
            weights["target_weight"] = weights["target_weight"].map(lambda x: f"{x:.2%}")
            st.dataframe(weights, use_container_width=True, hide_index=True)
            st.metric("T-Bill target allocation", f"{result.tbill_cash_weight:.1%}")
            st.caption("T-Bill target is a separate instrument allocation, not cash.")
            if result.warnings:
                for warning in result.warnings:
                    st.warning(warning)
            exports["Portfolio allocation"] = weights
        else:
            section("Estimated order blotter")
            st.dataframe(blotter.orders, use_container_width=True, hide_index=True)
            a, b, c = st.columns(3)
            a.metric("Residual cash", money(blotter.residual_cash))
            b.metric("T-Bill target", money(blotter.tbill_target_mwk))
            c.metric("Estimated transaction costs", money(blotter.total_costs))
            for warning in blotter.warnings:
                st.warning(warning)
            exports["Order blotter"] = blotter.orders
        with st.expander("Optimisation diagnostics"):
            st.write("Covariance exclusions:", covariance.excluded)
            st.write("Notes:", covariance.notes + result.warnings)
            st.write("Solver status:", result.status)

elif page == "Backtest Analytics":
    section("Historical strategy evaluation", "Backtest results are shown only when explicitly generated and stored.")
    backtests = con.execute("SELECT * FROM backtest_results ORDER BY run_ts DESC").df()
    if backtests.empty:
        no_data("stored backtest results")
    else:
        st.dataframe(backtests, use_container_width=True, hide_index=True)
        exports["Backtest report"] = backtests

elif page == "Data & Model Health":
    section("Operational health", "Check database integrity, source verification, data freshness and model readiness.")
    a, b = st.columns(2)
    with a:
        st.markdown("**Database**")
        st.json(H.db_health(con))
        st.markdown("**Data freshness**")
        st.json(H.data_freshness(con))
    with b:
        st.markdown("**Configured data sources**")
        st.json(H.scraper_health(load_sources()))
        st.markdown("**Model**")
        st.json(H.model_health(con))
    audit = con.execute(
        "SELECT * FROM ingestion_audit_log ORDER BY fetched_at DESC LIMIT 50"
    ).df()
    section("Recent ingestion activity")
    if audit.empty:
        no_data("ingestion audit records")
    else:
        st.dataframe(audit, use_container_width=True, hide_index=True)

else:
    section("Download centre", "Export the result tables generated during this dashboard session.")
    if not exports:
        st.info("No exportable tables yet. Generate rankings, a portfolio allocation or a blotter first.")
    for name, frame in exports.items():
        with st.container(border=True):
            st.markdown(f"**{name}**")
            st.caption(f"{len(frame):,} rows • {len(frame.columns):,} columns")
            csv_col, pdf_col = st.columns(2)
            safe_name = name.lower().replace(" ", "_")
            csv_col.download_button(
                "Download CSV", to_csv_bytes(frame), f"{safe_name}.csv",
                mime="text/csv", use_container_width=True, key=f"csv_{safe_name}",
            )
            pdf_col.download_button(
                "Download PDF", to_pdf_bytes(frame, name), f"{safe_name}.pdf",
                mime="application/pdf", use_container_width=True, key=f"pdf_{safe_name}",
            )

st.divider()
st.markdown(
    '<p class="muted">MSE Quant • Research and decision-support software • '
    'No live execution • Data quality and source verification remain the operator\'s responsibility.</p>',
    unsafe_allow_html=True,
)
