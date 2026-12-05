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
CAPACITY = ROOT / "data" / "capacity_observations.csv"
CAPACITY = ROOT / "data" / "capacity_observations.csv"

@st.cache_data(ttl=300)
def load_data():
    return pd.read_csv(DATA)

@st.cache_data(ttl=300)
def load_log():
    if LOG.exists():
        return json.loads(LOG.read_text())
    return {}

@st.cache_data(ttl=300)
def load_capacity():
    if CAPACITY.exists():
        return pd.read_csv(CAPACITY)
    return pd.DataFrame(columns=["company", "symbol", "project", "stage", "gross_mw", "reporting_date", "source_title", "source_url", "captured_at", "review_status", "notes"])

@st.cache_data(ttl=300)
def load_capacity():
    if CAPACITY.exists():
        return pd.read_csv(CAPACITY)
    return pd.DataFrame(columns=["company","symbol","project","stage","gross_mw","reporting_date","source_title","source_url","captured_at","review_status","notes"])

df = load_data()
log = load_log()
cap = load_capacity()
cap = load_capacity()
st.title("⚡ India Power Intelligence")
st.caption("Listed Indian power, generation, renewables, T&D, EPC and equipment peer tracker")

if st.button("Refresh dashboard data"):
    st.cache_data.clear()
    st.rerun()

if log.get("refreshed_at"):
    refreshed = datetime.fromisoformat(log["refreshed_at"].replace("Z", "+00:00"))
    st.caption(f"Last automated financial/market refresh: {refreshed.strftime('%d %b %Y, %I:%M %p UTC')} | {log.get('observations_written', 0)} observations | {len(log.get('errors', []))} collection errors")
else:
    st.warning("No automated refresh log found yet. Run the GitHub Actions workflow.")

st.warning("Financial and market figures are secondary-source data from Yahoo Finance and must be checked against company filings. Capacity is shown only when supported by a company disclosure and marked Verified.")

pages = ["Market overview", "Capacity tracker", "Company comparison", "Company directory", "Data history", "Methodology"]
page = st.sidebar.radio("Workspace", pages)

numeric_fields = ["operational_mw", "under_construction_mw", "awarded_pipeline_mw", "net_sales_cr", "ebitda_cr", "pat_cr", "gross_debt_cr", "net_debt_cr", "net_debt_ebitda", "market_cap_cr"]
for col in numeric_fields:
    if col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")

# Only verified project records feed the gross-capacity totals. Project-level rows
# are retained so the source, stage and reporting date remain auditable.
verified = cap.copy()
if not verified.empty and "review_status" in verified:
    verified = verified[verified["review_status"].astype(str).str.lower().eq("verified")].copy()
    verified["gross_mw"] = pd.to_numeric(verified["gross_mw"], errors="coerce")
    verified = verified.dropna(subset=["gross_mw"])
    if "project" in verified:
        verified = verified.sort_values("reporting_date").drop_duplicates(["company", "project", "stage"], keep="last")
else:
    verified = pd.DataFrame(columns=cap.columns)

verified = cap.copy()
if not verified.empty and "review_status" in verified.columns:
    verified = verified[verified["review_status"].astype(str).str.lower().eq("verified")].copy()
    verified["gross_mw"] = pd.to_numeric(verified["gross_mw"], errors="coerce")
    verified = verified.dropna(subset=["gross_mw"])

if page == "Market overview":
    st.subheader("Market overview")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Companies", len(df))
    c2.metric("With financial data", int(df["net_sales_cr"].notna().sum()))
    c3.metric("With market cap", int(df["market_cap_cr"].notna().sum()))
    c4.metric("Companies with verified capacity", int(verified["company"].nunique()) if not verified.empty else 0)
    st.subheader("Latest financial and market snapshot")
    show_cols = ["company", "segment", "net_sales_cr", "ebitda_cr", "pat_cr", "net_debt_cr", "net_debt_ebitda", "market_cap_cr", "data_status"]
    st.dataframe(df[[c for c in show_cols if c in df.columns]], use_container_width=True, hide_index=True)
    ready = df.dropna(subset=["market_cap_cr"])
    if not ready.empty:
        st.plotly_chart(px.bar(ready.sort_values("market_cap_cr", ascending=False), x="company", y="market_cap_cr", color="segment", title="Market capitalisation (₹ crore)"), use_container_width=True)

elif page == "Capacity tracker":
    st.subheader("Gross installed capacity (MW)")
    st.caption("Primary measure: full project capacity, without adjusting for the listed company's ownership percentage. Operational, under-construction and awarded pipeline are kept separate.")
    if not verified.empty:
        operational = verified[verified["stage"].astype(str).str.lower().isin(["operational", "commissioned"])]
        under_construction = verified[verified["stage"].astype(str).str.lower().isin(["under construction", "under_construction"])]
        awarded = verified[verified["stage"].astype(str).str.lower().isin(["awarded", "signed ppa", "signed_ppa"])]
        a,b,c = st.columns(3)
        a.metric("Verified operational MW", f"{operational['gross_mw'].sum():,.1f}")
        b.metric("Verified under-construction MW", f"{under_construction['gross_mw'].sum():,.1f}")
        c.metric("Verified awarded / signed-PPA MW", f"{awarded['gross_mw'].sum():,.1f}")
        if not operational.empty:
            totals = operational.groupby("company", as_index=False)["gross_mw"].sum().sort_values("gross_mw", ascending=False)
            st.plotly_chart(px.bar(totals, x="company", y="gross_mw", title="Verified gross operational capacity by company (MW)"), use_container_width=True)
        st.dataframe(verified.sort_values(["company","stage"]), use_container_width=True, hide_index=True)
        st.download_button("Download verified capacity records", verified.to_csv(index=False), "verified_capacity.csv", "text/csv")
    else:
        st.info("No capacity records are marked Verified yet. The tracker deliberately shows no estimated or invented MW figures.")
    st.markdown("**Capacity data workflow:** add one row per project and reporting stage to `data/capacity_observations.csv`. Include the disclosure URL and reporting date. Set `review_status` to `Verified` only after checking the source document.")

elif page == "Capacity tracker":
    st.subheader("Gross installed capacity (MW)")
    st.caption("Full project capacity, without adjusting for ownership percentage. Operational, under-construction and awarded / signed-PPA capacity are separate.")
    if not verified.empty:
        stages = verified["stage"].astype(str).str.lower()
        op = verified[stages.isin(["operational", "commissioned"])]
        uc = verified[stages.isin(["under construction", "under_construction"])]
        aw = verified[stages.isin(["awarded", "signed ppa", "signed_ppa"])]
        a, b, c = st.columns(3)
        a.metric("Verified operational MW", round(pd.to_numeric(op["gross_mw"], errors="coerce").sum(), 1))
        b.metric("Verified under-construction MW", round(pd.to_numeric(uc["gross_mw"], errors="coerce").sum(), 1))
        c.metric("Verified awarded / signed-PPA MW", round(pd.to_numeric(aw["gross_mw"], errors="coerce").sum(), 1))
        if not op.empty:
            totals = op.groupby("company", as_index=False)["gross_mw"].sum().sort_values("gross_mw", ascending=False)
            st.plotly_chart(px.bar(totals, x="company", y="gross_mw", title="Gross operational capacity by company (MW)"), use_container_width=True)
        st.dataframe(verified, use_container_width=True, hide_index=True)
        st.download_button("Download verified capacity records", verified.to_csv(index=False), "verified_capacity.csv", "text/csv")
    else:
        st.info("No capacity records are marked Verified yet. No estimated or invented MW figures are displayed.")
    st.caption("Records are maintained in data/capacity_observations.csv. Include project, stage, gross MW, reporting date and source URL. Mark Verified only after checking the disclosure.")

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
    st.subheader("Automated financial and market data history")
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
- **Gross operational MW:** full commissioned capacity of projects, not adjusted for shareholding.
- **Under-construction MW:** capacity physically under construction; kept separate from operational capacity.
- **Awarded / signed-PPA MW:** future capacity with an identifiable award or signed PPA; not counted as operational.
- **Excluded from capacity totals:** bids/tenders, unallocated pipeline, development pipeline and capacity without a traceable disclosure.
- **Financials:** Yahoo Finance secondary feed in this MVP; validate consolidated figures and reporting periods against NSE/BSE filings.
- **Net debt:** gross debt less cash, subject to consistent treatment of leases and restricted cash.
- **Source discipline:** retain disclosure URL, source title, reporting date, capture timestamp and review status for each project-level capacity record.
- **Comparability:** diversified companies may report subsidiary/JV projects; gross project capacity is not the same as attributable/equity-share capacity.
- **Important:** automated figures are screening inputs, not investment-grade verified data.
""")
    st.dataframe(pd.DataFrame({"Field": df.columns}), use_container_width=True, hide_index=True)
