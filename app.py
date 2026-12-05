import json
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="India Power Intelligence", page_icon="⚡", layout="wide")
ROOT = Path(__file__).parent
DATA = ROOT / "data" / "companies.csv"
LOG = ROOT / "data" / "refresh_log.json"
HISTORY = ROOT / "data" / "observations.csv"

@st.cache_data(ttl=300)
def load_data():
    return pd.read_csv(DATA)

@st.cache_data(ttl=300)
def load_log():
    if LOG.exists():
        return json.loads(LOG.read_text())
    return {}

df = load_data()
log = load_log()
st.title("⚡ India Power Intelligence")
st.caption("Listed Indian power, generation, renewables, T&D, EPC and equipment peer tracker")

if st.button("Refresh dashboard data"):
    st.cache_data.clear()
    st.rerun()

if log.get("refreshed_at"):
    refreshed = datetime.fromisoformat(log["refreshed_at"].replace("Z", "+00:00"))
    st.caption(f"Last automated refresh: {refreshed.strftime('%d %b %Y, %I:%M %p UTC')} | {log.get('observations_written', 0)} observations | {len(log.get('errors', []))} collection errors")
else:
    st.warning("No automated refresh log found yet. Run the GitHub Actions workflow.")

st.warning("Financial and market figures are secondary-source data from Yahoo Finance and must be checked against company filings. Operational MW capacity is intentionally blank until verified from disclosures.")

pages = ["Market overview", "Company comparison", "Company directory", "Data history", "Methodology"]
page = st.sidebar.radio("Workspace", pages)

numeric_fields = ["operational_mw", "net_sales_cr", "ebitda_cr", "pat_cr", "gross_debt_cr", "net_debt_cr", "net_debt_ebitda", "market_cap_cr"]
for col in numeric_fields:
    if col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")

if page == "Market overview":
    st.subheader("Market overview")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Companies", len(df))
    c2.metric("With financial data", int(df["net_sales_cr"].notna().sum()))
    c3.metric("With market cap", int(df["market_cap_cr"].notna().sum()))
    c4.metric("With verified MW", int(df["operational_mw"].notna().sum()))
    st.subheader("Latest financial and market snapshot")
    show_cols = ["company", "segment", "net_sales_cr", "ebitda_cr", "pat_cr", "net_debt_cr", "net_debt_ebitda", "market_cap_cr", "data_status"]
    st.dataframe(df[[c for c in show_cols if c in df.columns]], use_container_width=True, hide_index=True)
    ready = df.dropna(subset=["market_cap_cr"])
    if not ready.empty:
        st.plotly_chart(px.bar(ready.sort_values("market_cap_cr", ascending=False), x="company", y="market_cap_cr", color="segment", title="Market capitalisation (₹ crore)"), use_container_width=True)
    st.info("Capacity chart will appear when operational MW figures have been verified and loaded.")

elif page == "Company comparison":
    st.subheader("Peer comparison")
    names = st.multiselect("Select companies", df["company"].tolist(), default=df["company"].head(min(5, len(df))).tolist())
    metric = st.selectbox("Metric", numeric_fields, index=numeric_fields.index("net_sales_cr"))
    subset = df[df["company"].isin(names)][["company", "segment", metric, "period_end", "source_url"]]
    st.dataframe(subset, use_container_width=True, hide_index=True)
    chart = subset.dropna(subset=[metric])
    if not chart.empty:
        st.plotly_chart(px.bar(chart, x="company", y=metric, color="segment", title=metric.replace("_", " ").title()), use_container_width=True)
    st.download_button("Download comparison CSV", subset.to_csv(index=False), "peer_comparison.csv", "text/csv")

elif page == "Company directory":
    st.subheader("Company directory")
    segments = ["All"] + sorted(df["segment"].dropna().unique().tolist())
    segment = st.selectbox("Segment", segments)
    view = df if segment == "All" else df[df["segment"] == segment]
    st.dataframe(view, use_container_width=True, hide_index=True)

elif page == "Data history":
    st.subheader("Automated data history")
    if HISTORY.exists():
        hist = pd.read_csv(HISTORY)
        if not hist.empty:
            hist["captured_at"] = pd.to_datetime(hist["captured_at"], errors="coerce", utc=True)
            companies = ["All"] + sorted(hist["company"].dropna().unique().tolist())
            selected = st.selectbox("Company", companies)
            if selected != "All":
                hist = hist[hist["company"] == selected]
            st.dataframe(hist.sort_values("captured_at", ascending=False), use_container_width=True, hide_index=True)
            st.download_button("Download observation history", hist.to_csv(index=False), "observations.csv", "text/csv")
        else:
            st.info("No observations have been collected yet.")
    else:
        st.info("History file will appear after the first successful refresh.")
    if log.get("errors"):
        st.subheader("Collection errors")
        st.dataframe(pd.DataFrame(log["errors"]), use_container_width=True, hide_index=True)

else:
    st.subheader("Methodology and data dictionary")
    st.markdown("""
- **Operational MW:** commissioned operating capacity; keep under-construction and awarded pipeline separate.
- **Financials:** Yahoo Finance secondary feed in this MVP; validate consolidated figures and reporting periods against NSE/BSE filings.
- **Net debt:** gross debt less cash, subject to consistent treatment of leases and restricted cash.
- **Market capitalisation:** date-sensitive secondary-source value; compare peers using the same capture date.
- **Source discipline:** retain source URL, capture timestamp and reporting period for every observation.
- **Comparability:** distinguish owned capacity from platform/AUM, equity share from gross capacity, and operational from pipeline capacity.
- **Important:** automated figures are screening inputs, not investment-grade verified data.
""")
    st.dataframe(pd.DataFrame({"Field": df.columns}), use_container_width=True, hide_index=True)
