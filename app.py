"""MSE Quant research dashboard. All views are backed by the real DuckDB database."""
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

st.set_page_config(page_title="MSE Quant | Research Terminal", page_icon="M", layout="wide", initial_sidebar_state="collapsed")

# Visual language: institutional research terminal. Ink/navy surfaces, restrained teal accent,
# tabular metrics, editorial hierarchy. CSS only changes presentation, never data semantics.
st.markdown("""
<style>
:root { --mq-ink:#101b2b; --mq-muted:#65748a; --mq-line:#dce3eb; --mq-paper:#f5f7fa;
        --mq-panel:#ffffff; --mq-accent:#087f8c; --mq-accent-soft:#e4f3f4; }
[data-testid="stAppViewContainer"] { background:var(--mq-paper); color:var(--mq-ink); }
[data-testid="stHeader"] { background:transparent; }
[data-testid="stSidebar"] { background:#111d2e; border-right:1px solid #24344a; }
[data-testid="stSidebar"] * { color:#dbe5ef; }
[data-testid="stSidebar"] [data-testid="stRadio"] label { padding:7px 10px; border-radius:7px; }
[data-testid="stSidebar"] [data-testid="stRadio"] label:hover { background:#203149; }
[data-testid="stSidebar"] hr { border-color:#2b3b51; }
.block-container { padding-top:1.45rem; padding-bottom:2.5rem; max-width:1500px; }
h1,h2,h3 { color:var(--mq-ink); letter-spacing:-.035em; }
h1 { font-size:2.15rem !important; font-weight:720 !important; }
h2 { font-size:1.42rem !important; font-weight:680 !important; }
h3 { font-size:1.05rem !important; font-weight:650 !important; }
p, label, .stCaption { color:var(--mq-muted); }
[data-testid="stMetric"] { background:var(--mq-panel); border:1px solid var(--mq-line); border-radius:10px;
  padding:15px 17px; box-shadow:0 1px 2px rgba(16,27,43,.025); }
[data-testid="stMetricLabel"] { font-size:.76rem; font-weight:650; text-transform:uppercase; letter-spacing:.065em; }
[data-testid="stMetricValue"] { color:var(--mq-ink); font-weight:730; font-variant-numeric:tabular-nums; }
[data-testid="stDataFrame"], [data-testid="stTable"] { border:1px solid var(--mq-line); border-radius:9px; overflow:hidden; }
.stButton button[kind="primary"] { background:var(--mq-accent); border-color:var(--mq-accent); }
.stButton button { border-radius:7px; font-weight:620; }
[data-testid="stDownloadButton"] button { border-radius:7px; }
hr { border-color:var(--mq-line); }
.mq-brand { font-size:1.05rem; font-weight:760; letter-spacing:.04em; color:#f5f8fc; padding:5px 0 2px; }
.mq-brand-sub { font-size:.72rem; color:#91a5bc; text-transform:uppercase; letter-spacing:.13em; margin-bottom:1.2rem; }
.mq-eyebrow { color:var(--mq-accent); text-transform:uppercase; font-size:.72rem; font-weight:750; letter-spacing:.14em; }
.mq-title { font-size:2.05rem; font-weight:760; letter-spacing:-.045em; color:var(--mq-ink); line-height:1.13; margin:.18rem 0 .3rem; }
.mq-subtitle { color:var(--mq-muted); font-size:.92rem; margin-bottom:1.25rem; }
.mq-panel { background:var(--mq-panel); border:1px solid var(--mq-line); border-radius:10px; padding:17px 19px; }
.mq-panel-title { font-size:.92rem; font-weight:700; color:var(--mq-ink); margin-bottom:.55rem; }
.mq-status { display:inline-block; border-radius:999px; padding:4px 9px; font-size:.72rem; font-weight:700;
  letter-spacing:.035em; background:var(--mq-accent-soft); color:#07636d; }
.mq-status-muted { background:#e9edf2; color:#58677a; }
.mq-empty-title { font-size:1.02rem; font-weight:700; color:var(--mq-ink); margin-bottom:.35rem; }
.mq-empty-copy { font-size:.87rem; color:var(--mq-muted); line-height:1.55; }
.mq-sidebar-foot { color:#8ea2b9; font-size:.72rem; line-height:1.55; }
.mq-topbar { display:flex; align-items:center; justify-content:space-between; padding:.45rem 0 .2rem; }
.mq-brand { font-size:1.12rem; font-weight:800; letter-spacing:.06em; color:var(--mq-ink); }
.mq-brand-sub { font-size:.68rem; color:var(--mq-muted); text-transform:uppercase; letter-spacing:.14em; margin:0; }
div[data-testid="stRadio"] > div[role="radiogroup"] { gap:.35rem; flex-wrap:wrap; }
div[data-testid="stRadio"] > div[role="radiogroup"] label { border:1px solid var(--mq-line); border-radius:8px; padding:.48rem .82rem; background:#fff; }
div[data-testid="stRadio"] > div[role="radiogroup"] label:has(input:checked) { background:#10243a; border-color:#10243a; color:#fff; }
div[data-testid="stRadio"] > div[role="radiogroup"] label:has(input:checked) * { color:#fff !important; }
div[data-testid="stRadio"] > label { display:none; }
[data-testid="stSidebar"] { display:none; }
</style>
""", unsafe_allow_html=True)

con = connect(os.getenv("MSE_DB_PATH", "data/database/mse.duckdb"))
migrate(con)


@st.cache_data(ttl=60)
def quotes():
    return con.execute("SELECT * FROM raw_daily_quotes ORDER BY trade_date").df()


def nodata(what):
    st.info(f"No {what} in the database yet. Run ingestion (see RUNBOOK.md). This dashboard never simulates market data.")


def page_header(eyebrow, title, subtitle):
    st.markdown(f'<div class="mq-eyebrow">{eyebrow}</div><div class="mq-title">{title}</div><div class="mq-subtitle">{subtitle}</div>', unsafe_allow_html=True)


def panel_title(title, note=None):
    st.markdown(f"### {title}")
    if note:
        st.caption(note)


brand, status = st.columns([2, 5], vertical_alignment="center")
with brand:
    st.markdown('<div class="mq-brand">MSE QUANT</div><div class="mq-brand-sub">Research terminal · Malawi</div>', unsafe_allow_html=True)
with status:
    st.caption("MARKET INTELLIGENCE  /  RESEARCH & PORTFOLIO WORKSPACE")
page = st.radio("WORKSPACE", [
    "Overview", "Market Data", "Quantitative Rankings", "Portfolio Construction", "Order Blotter",
    "Backtest Analytics", "Data & Model Health", "Exports"
], horizontal=True, label_visibility="collapsed")
st.markdown("---")

q = quotes()
exports: dict[str, pd.DataFrame] = st.session_state.setdefault("exports", {})

if page == "Overview":
    cov = coverage_report(con)
    page_header("Market intelligence / Overview", "Research overview", "A single view of market coverage, model readiness, and paper-trading progress.")
    model = H.model_health(con)
    paper = PT.status(con, "default")
    coverage = cov.get("quotes") or {}
    quote_count = coverage.get("rows", coverage.get("count", 0)) if isinstance(coverage, dict) else 0
    latest_date = coverage.get("latest_date", coverage.get("max_date", "—")) if isinstance(coverage, dict) else "—"
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Quote records", f"{quote_count:,}" if isinstance(quote_count, (int, float)) else str(quote_count))
    m2.metric("Latest market date", str(latest_date)[:10] if latest_date else "—")
    m3.metric("Model readiness", "Ready" if model.get("ok") else "Blocked")
    m4.metric("Paper-trading window", f'{paper.get("days_recorded", 0)} / {paper.get("calendar_days", 0)} days')
    st.markdown("")
    left, right = st.columns([1.45, 1], gap="large")
    with left:
        panel_title("Market coverage", "Validated records currently present in the local database.")
        if cov.get("quotes"):
            st.json(cov["quotes"], expanded=True)
        else:
            st.markdown('<div class="mq-panel"><div class="mq-empty-title">No market history loaded</div><div class="mq-empty-copy">The research views become available after genuine MSE daily reports are retrieved, parsed, and validated. No sample prices are used.</div></div>', unsafe_allow_html=True)
        if not q.empty:
            issues = validate_quotes(q)
            st.metric("Data quality findings", len(issues))
            if issues:
                st.dataframe(pd.DataFrame(issues), use_container_width=True)
    with right:
        panel_title("Model status")
        st.json(model, expanded=True)
        panel_title("Paper trading")
        st.json(paper, expanded=True)
    st.markdown("")
    st.caption("Market-data provenance and validation take precedence over displaying placeholder analytics.")

elif page == "Market Data":
    page_header("Data / Market", "Market data", "Price, volume, index, and macroeconomic history from ingested source records.")
    if q.empty:
        nodata("daily quotes")
    else:
        tickers = sorted(q.ticker.unique())
        selected = st.multiselect("Counters", tickers, default=tickers[:min(3, len(tickers))])
        if selected:
            price_tab, volume_tab = st.tabs(["Closing prices", "Trading volume"])
            with price_tab:
                st.line_chart(q[q.ticker.isin(selected)].pivot(index="trade_date", columns="ticker", values="close"), use_container_width=True)
            with volume_tab:
                st.bar_chart(q[q.ticker.isin(selected)].pivot(index="trade_date", columns="ticker", values="volume"), use_container_width=True)
    st.markdown("---")
    a, b = st.columns(2, gap="large")
    with a:
        panel_title("MASI index")
        masi = con.execute("SELECT * FROM masi_index ORDER BY index_date").df()
        if not masi.empty:
            st.line_chart(masi.set_index("index_date")["masi"], use_container_width=True)
        else:
            nodata("MASI history")
    with b:
        panel_title("Macro indicators")
        mac = con.execute("SELECT * FROM macro_indicators ORDER BY date").df()
        if not mac.empty:
            st.dataframe(mac, use_container_width=True)
        else:
            nodata("macro indicators")
    with st.expander("Coverage by counter"):
        st.json(coverage_report(con)["by_counter"], expanded=True)

elif page == "Quantitative Rankings":
    page_header("Signals / Cross-sectional", "Quantitative rankings", "Latest model-generated expected excess-return ranking across listed counters.")
    predictions = con.execute("SELECT * FROM model_predictions ORDER BY run_date DESC, risk_rank").df()
    if predictions.empty:
        nodata("predictions")
    else:
        latest = predictions[predictions.run_date == predictions.run_date.max()]
        st.dataframe(latest, use_container_width=True, hide_index=True)
        exports["Model rankings"] = latest
        st.caption("Scores are cross-sectional z-scores of the Ridge + LightGBM ensemble. See MODEL_CARD.md for validation status.")

elif page in ("Portfolio Construction", "Order Blotter"):
    page_header("Portfolio / Execution", page, "Risk-aware allocation and order preparation. Trading costs and market liquidity constraints are enforced.")
    profs = load_profiles()
    name = st.selectbox("Risk profile", list(profs))
    c1, c2 = st.columns(2)
    with c1:
        capital = st.number_input("Investable capital (MWK)", 500_000, 500_000_000, 5_000_000, 100_000)
        cash = st.number_input("Cash on hand (MWK)", 0.0, 1e12, float(capital))
    with c2:
        adv_fraction = st.slider("Maximum fraction of ADV per position", 0.05, 0.5, 0.20)
        alpha_scale = st.number_input("Alpha scale (20-day return per z-score)", 0.001, 0.2, 0.02)
    st.caption("Existing holdings (ticker and shares).")
    holdings_df = st.data_editor(pd.DataFrame({"ticker": pd.Series(dtype=str), "shares": pd.Series(dtype=int)}), num_rows="dynamic", use_container_width=True)
    if st.button("Construct portfolio", type="primary"):
        try:
            panels = pipeline.load_panels(con)
            if panels is None:
                raise RuntimeError("No panel data. Quotes and MASI history are required.")
            pred_df = con.execute("SELECT ticker, predicted_excess_return FROM model_predictions WHERE run_date=(SELECT max(run_date) FROM model_predictions)").df()
            if pred_df.empty:
                raise RuntimeError("No predictions. Train and predict first.")
            holdings = {row.ticker: int(row.shares) for row in holdings_df.dropna().itertuples()}
            result, blotter, covariance = pipeline.construct(
                con, panels, pred_df.set_index("ticker").predicted_excess_return, profs[name],
                capital, holdings, cash, load_schedule(), alpha_scale, adv_fraction
            )
            st.session_state["result"] = (result, blotter, covariance)
        except (OptimizationError, CostConfigError, RuntimeError, ValueError) as exc:
            st.error(f"{type(exc).__name__}: {exc}")
    if "result" in st.session_state:
        result, blotter, covariance = st.session_state["result"]
        if page == "Portfolio Construction":
            allocation = result.weights.rename("target_weight").reset_index()
            st.dataframe(allocation, use_container_width=True, hide_index=True)
            exports["Portfolio allocation"] = allocation
            st.metric("T-Bill target weight", f"{result.tbill_cash_weight:.1%}")
            with st.expander("Allocation notes and exclusions"):
                st.write({"excluded_from_covariance": covariance.excluded, "notes": covariance.notes + result.warnings})
        else:
            st.dataframe(blotter.orders, use_container_width=True, hide_index=True)
            exports["Order blotter"] = blotter.orders
            a, b, c = st.columns(3)
            a.metric("Residual cash (MWK)", f"{blotter.residual_cash:,.0f}")
            b.metric("T-Bill target (MWK)", f"{blotter.tbill_target_mwk:,.0f}")
            c.metric("Estimated costs (MWK)", f"{blotter.total_costs:,.0f}")
            for warning in blotter.warnings:
                st.warning(warning)

elif page == "Backtest Analytics":
    page_header("Performance / Research", "Backtest analytics", "Historical strategy evaluation. Results are shown only when a real-data run has been stored.")
    backtests = con.execute("SELECT * FROM backtest_results ORDER BY run_ts DESC").df()
    if backtests.empty:
        nodata("stored backtest results (no real-data run recorded)")
    else:
        st.dataframe(backtests, use_container_width=True, hide_index=True)
        exports["Backtest report"] = backtests

elif page == "Data & Model Health":
    page_header("Operations / Integrity", "Data & model health", "Database, ingestion freshness, source status, and model diagnostics.")
    a, b = st.columns(2, gap="large")
    with a:
        panel_title("Database")
        st.json(H.db_health(con), expanded=True)
        panel_title("Data freshness")
        st.json(H.data_freshness(con), expanded=True)
    with b:
        panel_title("Source registry")
        st.json(H.scraper_health(load_sources()), expanded=True)
        panel_title("Model diagnostics")
        st.json(H.model_health(con), expanded=True)
    panel_title("Recent ingestion audit", "Latest 50 ingestion events.")
    audit = con.execute("SELECT * FROM ingestion_audit_log ORDER BY fetched_at DESC LIMIT 50").df()
    st.dataframe(audit, use_container_width=True, hide_index=True)

else:
    page_header("Output / Reports", "Exports", "Download tables generated during this session as CSV or PDF.")
    if not exports:
        st.markdown('<div class="mq-panel"><div class="mq-empty-title">No exports prepared</div><div class="mq-empty-copy">Generate rankings, a portfolio allocation, or a blotter first. Export options will appear here.</div></div>', unsafe_allow_html=True)
    for key, frame in exports.items():
        st.markdown(f"**{key}**")
        csv_col, pdf_col = st.columns(2)
        csv_col.download_button("Download CSV", to_csv_bytes(frame), f"{key.replace(' ', '_')}.csv", key=f"{key}_csv", use_container_width=True)
        pdf_col.download_button("Download PDF", to_pdf_bytes(frame, key), f"{key.replace(' ', '_')}.pdf", key=f"{key}_pdf", use_container_width=True)
        st.markdown("")
