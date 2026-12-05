import streamlit as st
import pandas as pd
import plotly.express as px
from pathlib import Path

st.set_page_config(page_title="India Power Intelligence", page_icon="⚡", layout="wide")
DATA = Path(__file__).parent / "data" / "companies.csv"

@st.cache_data
def load_data():
    return pd.read_csv(DATA)

df = load_data()
st.title("⚡ India Power Intelligence")
st.caption("Listed Indian power, generation and renewable-platform peer tracker | MVP")
st.warning("Starter dataset only: financial and operating fields are blank until populated from verified company disclosures. Do not use illustrative company-universe entries as investment research.")

pages = ["Market overview", "Company comparison", "Company directory", "Data management", "Methodology"]
page = st.sidebar.radio("Workspace", pages)

if page == "Market overview":
    st.subheader("Market overview")
    c1, c2, c3 = st.columns(3)
    c1.metric("Companies in starter universe", len(df))
    c2.metric("Companies with capacity data", int(df["operational_mw"].notna().sum()))
    c3.metric("Companies with financial data", int(df["net_sales_cr"].notna().sum()))
    ready = df.dropna(subset=["operational_mw"])
    if not ready.empty:
        st.plotly_chart(px.bar(ready.sort_values("operational_mw", ascending=False), x="company", y="operational_mw", color="segment", title="Operational capacity (MW)"), use_container_width=True)
    else:
        st.info("Capacity chart will appear once verified MW data is loaded.")
    st.dataframe(df[["company", "nse_symbol", "segment", "operational_mw", "data_status"]], use_container_width=True, hide_index=True)

elif page == "Company comparison":
    st.subheader("Peer comparison")
    names = st.multiselect("Select companies", df["company"].tolist(), default=df["company"].head(min(5, len(df))).tolist())
    metric = st.selectbox("Metric", ["operational_mw", "net_sales_cr", "ebitda_cr", "pat_cr", "net_debt_cr", "net_debt_ebitda", "market_cap_cr"])
    subset = df[df["company"].isin(names)][["company", "segment", metric, "period_end", "source_url"]]
    st.dataframe(subset, use_container_width=True, hide_index=True)
    chart = subset.dropna(subset=[metric])
    if not chart.empty:
        st.plotly_chart(px.bar(chart, x="company", y=metric, color="segment", title=metric.replace("_", " ").title()), use_container_width=True)
    st.download_button("Download selected comparison (CSV)", subset.to_csv(index=False), "peer_comparison.csv", "text/csv")

elif page == "Company directory":
    st.subheader("Company directory")
    segments = ["All"] + sorted(df["segment"].dropna().unique().tolist())
    segment = st.selectbox("Segment", segments)
    view = df if segment == "All" else df[df["segment"] == segment]
    st.dataframe(view, use_container_width=True, hide_index=True)

elif page == "Data management":
    st.subheader("Update data")
    st.write("Upload a CSV using the same column structure to replace the local tracker dataset.")
    upload = st.file_uploader("Company data CSV", type=["csv"])
    if upload:
        incoming = pd.read_csv(upload)
        required = set(df.columns)
        missing = required - set(incoming.columns)
        if missing:
            st.error("Missing columns: " + ", ".join(sorted(missing)))
        else:
            st.dataframe(incoming, use_container_width=True, hide_index=True)
            st.info("For this hosted MVP, uploads are session-only. Commit approved data updates to data/companies.csv in GitHub to persist them.")
    st.download_button("Download current template", df.to_csv(index=False), "companies_template.csv", "text/csv")

else:
    st.subheader("Methodology and data dictionary")
    st.markdown("""
- **Operational MW:** commissioned operating capacity; keep under-construction and awarded pipeline separate in later versions.
- **Net sales / EBITDA / PAT:** consolidated annual or trailing-twelve-month figures; record the reporting period.
- **Net debt:** gross debt less cash and cash equivalents; disclose lease liabilities treatment consistently.
- **Net debt / EBITDA:** calculate using matching consolidated periods and clearly flag non-meaningful values.
- **Market capitalisation:** capture date-stamped value; do not mix dates across peers.
- **Source discipline:** prefer annual reports, exchange filings, investor presentations and official operating updates. Store source URL and period end for every observation.
- **Comparability:** distinguish owned capacity from platform/AUM, equity share from gross capacity, and operational from pipeline capacity.
""")
    st.dataframe(pd.DataFrame({"Field": df.columns, "Description": [
        "Company name", "NSE trading symbol", "Business segment", "Listing status",
        "Operating commissioned capacity in MW", "Consolidated net sales (₹ crore)",
        "Consolidated EBITDA (₹ crore)", "Consolidated PAT (₹ crore)",
        "Gross debt (₹ crore)", "Net debt (₹ crore)", "Net debt / EBITDA",
        "Market capitalisation (₹ crore)", "Data validation status", "Reporting period end",
        "Source URL"
    ]}), use_container_width=True, hide_index=True)
