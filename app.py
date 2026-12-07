import json
import base64
from datetime import datetime
from pathlib import Path

import pandas as pd
import plotly.express as px
import streamlit as st

st.set_page_config(page_title="India Power Intelligence", page_icon="assets/power_logo.svg", layout="wide")
ROOT = Path(__file__).parent
DATA = ROOT / "data" / "companies.csv"
LOG = ROOT / "data" / "refresh_log.json"
HISTORY = ROOT / "data" / "observations.csv"
CAPACITY = ROOT / "data" / "capacity_observations.csv"
CAPACITY_REGISTRY = ROOT / "data" / "capacity_source_registry.csv"
CAPACITY_LOG = ROOT / "data" / "capacity_discovery_log.json"
CAPACITY_CANDIDATES = ROOT / "data" / "capacity_candidates.csv"
CAPACITY_EXTRACTION_LOG = ROOT / "data" / "capacity_extraction_log.json"

LOGO_DATA = base64.b64encode((ROOT / "assets" / "power_logo.svg").read_bytes()).decode("utf-8")
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap');
html, body, [class*="css"] {font-family: Inter, sans-serif;}
.stApp {background: #f5f8fc;}
.block-container {padding-top: 1.2rem; padding-bottom: 2rem; max-width: 1500px;}
[data-testid="stSidebar"] {background: linear-gradient(180deg,#f8fbff 0%,#edf3fa 100%); border-right:1px solid #dbe5f1;}
[data-testid="stSidebar"] [data-testid="stRadio"] > label {
  color:#173b63; font-size:12px; font-weight:800; letter-spacing:1.2px;
  text-transform:uppercase; margin:8px 0 12px 2px;
}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] {gap:6px;}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] label > div:first-child {
  display:none !important;
}
[data-testid="stSidebar"] [data-testid="stRadio"] [data-baseweb="radio"] > div:first-child,
[data-testid="stSidebar"] [data-testid="stRadio"] input[type="radio"] {
  display:none !important;
  visibility:hidden !important;
  width:0 !important;
  margin:0 !important;
}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] label {
  background:rgba(255,255,255,.78); border:1px solid #e1eaf4;
  border-radius:10px; padding:9px 11px; margin:0;
  color:#284766; font-size:13px; font-weight:650;
  transition:all .18s ease;
}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] label:hover {
  background:#e8f1fb; border-color:#a9c5e3; color:#0b477c;
}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] label:has(input:checked) {
  background:linear-gradient(100deg,#103b68 0%,#176b91 100%);
  border-color:#17618a; color:#ffffff;
  box-shadow:0 3px 10px rgba(16,59,104,.16);
}
[data-testid="stSidebar"] [data-testid="stRadio"] [role="radiogroup"] label:has(input:checked) * {
  color:#ffffff;
}
[data-testid="stMetric"] {background:#fff; border:1px solid #e2eaf4; padding:16px 18px; border-radius:14px; box-shadow:0 3px 12px rgba(18,59,104,.05);}
[data-testid="stDataFrame"], [data-testid="stTable"] {border:1px solid #e1e9f3; border-radius:12px; overflow:hidden;}
/* Premium table header styling */
[data-testid="stDataFrame"] [role="columnheader"],
[data-testid="stTable"] thead tr th {
  background: linear-gradient(105deg,#0b315b 0%,#14558a 58%,#16834a 100%) !important;
  color: #ffffff !important;
  font-weight: 700 !important;
  border-bottom: 2px solid #d6ad55 !important;
  letter-spacing: .25px !important;
}
[data-testid="stDataFrame"] [role="columnheader"] *,
[data-testid="stTable"] thead tr th * {
  color: #ffffff !important;
  font-weight: 700 !important;
}
h1,h2,h3 {color:#102f56;}
.ipi-header {display:flex;align-items:center;gap:18px;background:#fff;border-bottom:4px solid #2386df;padding:10px 20px;border-radius:16px;margin:0 0 22px 0;box-shadow:0 4px 18px rgba(17,54,94,.07);}
.ipi-header img {width:82px;height:82px;object-fit:contain;}
.ipi-name {font-size:30px;font-weight:800;letter-spacing:-.7px;color:#12365f;line-height:1.15;}
.ipi-tagline {font-size:15px;font-style:italic;color:#385879;margin-top:5px;letter-spacing:.2px;}
.ipi-divider {height:48px;border-left:2px solid #d6e0ec;margin:0 4px;}
.ipi-flag {margin-left:auto;font-size:27px;}
.ipi-hero {position:relative;overflow:hidden;border-radius:13px;padding:15px 22px;color:#fff;background:linear-gradient(105deg,#0c3b70 0%,#155a99 52%,#173c62 100%);box-shadow:0 5px 16px rgba(13,54,96,.12);margin:0 0 14px 0;}
.ipi-hero h2 {color:#fff;font-size:24px;margin:0 0 2px 0;font-weight:800;line-height:1.15;}
.ipi-hero p {color:#e9f3ff;font-size:14px;margin:0 0 9px 0;}
.ipi-pills {display:flex;gap:7px;flex-wrap:nowrap;align-items:center;overflow-x:auto;white-space:nowrap;}
.ipi-pill {background:rgba(255,255,255,.13);border:1px solid rgba(255,255,255,.22);border-radius:20px;padding:4px 9px;font-size:11px;font-weight:600;flex:0 0 auto;}
.ipi-section {background:#fff;border:1px solid #e1eaf4;border-radius:13px;padding:13px 17px;margin:18px 0 10px 0;font-size:20px;font-weight:750;color:#132f52;}
div.stButton>button {border-radius:9px;font-weight:600;}
@media(max-width:700px){.ipi-hero{padding:12px 14px}.ipi-hero h2{font-size:20px}.ipi-hero p{font-size:12px}.ipi-pills{gap:5px}.ipi-pill{font-size:10px;padding:4px 7px}.ipi-name{font-size:21px}.ipi-header img{width:58px;height:58px}.ipi-divider{display:none}.ipi-tagline{font-size:12px}.ipi-hero h2{font-size:25px}}
</style>
""", unsafe_allow_html=True)
header_col, refresh_col = st.columns([5.2, 1.35], vertical_alignment="center")
with header_col:
    st.markdown(f"""
    <div class="ipi-header">
      <img src="data:image/svg+xml;base64,{LOGO_DATA}" alt="India Power Intelligence logo"/>
      <div><div class="ipi-name">India Power Intelligence</div><div class="ipi-tagline">Data&nbsp; • &nbsp;Insights</div></div>
      <div class="ipi-flag">🇮🇳</div>
    </div>
    """, unsafe_allow_html=True)
with refresh_col:
    if st.button("↻ Refresh data", key="top_refresh", use_container_width=True, help="Reload the latest collected financial, market and capacity data"):
        st.cache_data.clear()
        st.rerun()

@st.cache_data(ttl=300)
def load_data():
    return pd.read_csv(DATA)

@st.cache_data(ttl=300)
def load_log():
    if LOG.exists():
        return json.loads(LOG.read_text())
    return {}

@st.cache_data(ttl=300)
def load_capacity_registry():
    if CAPACITY_REGISTRY.exists():
        return pd.read_csv(CAPACITY_REGISTRY)
    return pd.DataFrame(columns=["company", "symbol", "source_page", "document_title", "document_url", "discovered_at", "review_status", "notes"])

@st.cache_data(ttl=300)
def load_capacity():
    if CAPACITY.exists():
        return pd.read_csv(CAPACITY)
    return pd.DataFrame(columns=["company", "symbol", "project", "stage", "gross_mw", "reporting_date", "source_title", "source_url", "captured_at", "review_status", "notes"])

df = load_data()
log = load_log()
cap = load_capacity()
registry = load_capacity_registry()

st.caption("Listed Indian power, generation, renewables, T&D, EPC and equipment peer tracker")


# Only rows explicitly marked Verified enter capacity totals.
verified = cap.copy()
if not verified.empty and "review_status" in verified.columns:
    verified = verified[verified["review_status"].astype(str).str.strip().str.lower().eq("verified")].copy()
    verified["gross_mw"] = pd.to_numeric(verified["gross_mw"], errors="coerce")
    verified = verified.dropna(subset=["gross_mw"])
    if {"company", "project", "stage", "reporting_date"}.issubset(verified.columns):
        verified = verified.sort_values("reporting_date").drop_duplicates(["company", "project", "stage"], keep="last")
else:
    verified = pd.DataFrame(columns=cap.columns)

if not verified.empty:
    op = verified[verified["stage"].astype(str).str.strip().str.lower().isin(["operational", "commissioned"])]
    capacity_totals = op.groupby("company", as_index=False).agg(
        gross_operational_mw=("gross_mw", "sum"),
        capacity_as_of=("reporting_date", "max")
    )
    df = df.merge(capacity_totals, on="company", how="left")
else:
    df["gross_operational_mw"] = pd.NA
    df["capacity_as_of"] = pd.NA

pages = ["Market overview", "Capacity tracker", "Company comparison", "Company directory", "Data history", "Methodology"]
page_icons = {
    "Market overview": "▦",
    "Capacity tracker": "⚡",
    "Company comparison": "⇄",
    "Company directory": "◉",
    "Data history": "◷",
    "Methodology": "ⓘ",
}
page = st.sidebar.radio(
    "✦  WORKSPACE",
    pages,
    format_func=lambda item: f"{page_icons[item]}   {item}",
)

numeric_fields = ["gross_operational_mw", "net_sales_cr", "ebitda_cr", "pat_cr", "gross_debt_cr", "net_debt_cr", "net_debt_ebitda", "market_cap_cr"]
for col in numeric_fields:
    if col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")

if page == "Market overview":
    st.markdown("""
    <div class="ipi-hero">
      <h2>India Power Intelligence</h2>
      <p>Real-time insights into India's power sector</p>
      <div class="ipi-pills">
        <span class="ipi-pill">✓ Installed Capacity</span>
        <span class="ipi-pill">✓ Financial Performance</span>
        <span class="ipi-pill">✓ Market Trends</span>
      </div>
    </div>
    <div class="ipi-section">⚡ &nbsp; Latest Financial and Market Snapshot</div>
    """, unsafe_allow_html=True)
    show_cols = ["company", "segment", "gross_operational_mw", "capacity_as_of", "net_sales_cr", "ebitda_cr", "pat_cr", "net_debt_cr", "net_debt_ebitda", "market_cap_cr", "data_status"]
    snapshot_display = df[[c for c in show_cols if c in df.columns]].rename(columns={
        "company": "Company",
        "segment": "Business Segment",
        "gross_operational_mw": "Operational Capacity (MW)",
        "capacity_as_of": "Capacity As Of",
        "net_sales_cr": "Revenue (₹ Cr)",
        "ebitda_cr": "EBITDA (₹ Cr)",
        "pat_cr": "Net Profit (₹ Cr)",
        "net_debt_cr": "Net Debt (₹ Cr)",
        "net_debt_ebitda": "Net Debt / EBITDA (x)",
        "market_cap_cr": "Market Cap (₹ Cr)",
        "data_status": "Data Status",
    })
    snapshot_config = {
        "Operational Capacity (MW)": st.column_config.NumberColumn("Operational Capacity (MW)", format="%,.0f"),
        "Capacity As Of": st.column_config.TextColumn("Capacity As Of"),
        "Revenue (₹ Cr)": st.column_config.NumberColumn("Revenue (₹ Cr)", format="%,.0f"),
        "EBITDA (₹ Cr)": st.column_config.NumberColumn("EBITDA (₹ Cr)", format="%,.0f"),
        "Net Profit (₹ Cr)": st.column_config.NumberColumn("Net Profit (₹ Cr)", format="%,.0f"),
        "Net Debt (₹ Cr)": st.column_config.NumberColumn("Net Debt (₹ Cr)", format="%,.0f"),
        "Net Debt / EBITDA (x)": st.column_config.NumberColumn("Net Debt / EBITDA (x)", format="%.2f"),
        "Market Cap (₹ Cr)": st.column_config.NumberColumn("Market Cap (₹ Cr)", format="%,.0f"),
    }
    # Keep Streamlit's native sortable grid; apply a subtle colour to the header cells.
    snapshot_styled = snapshot_display.style.set_table_styles([
        {
            "selector": "th.col_heading",
            "props": [
                ("background-color", "#163f68"),
                ("color", "#ffffff"),
                ("font-weight", "700"),
            ],
        }
    ])
    st.dataframe(
        snapshot_styled,
        use_container_width=True,
        hide_index=True,
        column_config=snapshot_config,
    )
    ready = df.dropna(subset=["market_cap_cr"])
    if not ready.empty:
        st.plotly_chart(px.bar(ready.sort_values("market_cap_cr", ascending=False), x="company", y="market_cap_cr", color="segment", title="Market capitalisation (₹ crore)"), use_container_width=True)

elif page == "Capacity tracker":
    st.subheader("Gross installed capacity (MW)")
    st.caption("Full project capacity, without adjusting for the listed company's ownership percentage. Reporting dates are shown per company; compare periods carefully.")
    if not verified.empty:
        stages = verified["stage"].astype(str).str.strip().str.lower()
        operational = verified[stages.isin(["operational", "commissioned"])]
        construction = verified[stages.isin(["under construction", "under_construction"])]
        awarded = verified[stages.isin(["awarded", "signed ppa", "signed_ppa"])]
        a, b, c = st.columns(3)
        a.metric("Verified operational MW", f"{operational['gross_mw'].sum():,.1f}")
        b.metric("Verified under-construction MW", f"{construction['gross_mw'].sum():,.1f}")
        c.metric("Verified awarded / signed-PPA MW", f"{awarded['gross_mw'].sum():,.1f}")
        if not operational.empty:
            totals = operational.groupby("company", as_index=False).agg(gross_mw=("gross_mw", "sum"), reporting_date=("reporting_date", "max")).sort_values("gross_mw", ascending=False)
            st.plotly_chart(px.bar(totals, x="company", y="gross_mw", hover_data=["reporting_date"], title="Gross operational capacity by company (MW)"), use_container_width=True)
        cols = [c for c in ["company", "symbol", "project", "stage", "gross_mw", "reporting_date", "source_title", "source_url", "review_status", "notes"] if c in verified.columns]
        st.dataframe(verified[cols], use_container_width=True, hide_index=True, column_config={"source_url": st.column_config.LinkColumn("Source document", display_text="Open source")})
        st.download_button("Download verified capacity records", verified.to_csv(index=False), "verified_capacity.csv", "text/csv")
    else:
        st.info("No capacity records are marked Verified yet. No estimated or invented MW figures are displayed.")

elif page == "Disclosure inbox":
    st.subheader("New capacity disclosures found")
    st.caption("The scheduled collector scans configured company investor-relations pages for reports and presentations. Discovered links remain Pending until capacity, stage, reporting date and source page are reviewed.")
    if not registry.empty:
        if "discovered_at" in registry.columns:
            registry = registry.sort_values("discovered_at", ascending=False)
        st.dataframe(registry, use_container_width=True, hide_index=True, column_config={"document_url": st.column_config.LinkColumn("Document", display_text="Open document"), "source_page": st.column_config.LinkColumn("Company IR page", display_text="Open IR page")})
        st.download_button("Download disclosure inbox", registry.to_csv(index=False), "capacity_source_registry.csv", "text/csv")
    else:
        st.info("No documents discovered yet. The inbox will populate after the next successful scheduled or manual GitHub Actions run.")
    if CAPACITY_LOG.exists():
        try:
            discovery_log = json.loads(CAPACITY_LOG.read_text())
            st.json(discovery_log)
        except Exception:
            st.caption("Discovery log is not readable yet.")

elif page == "PDF extraction candidates":
    st.subheader("PDF-extracted capacity candidates")
    st.caption("Automated quality controls prioritise issuer-attributed disclosures and filter national statistics, projections, targets, bids and weakly attributed snippets. Every row remains unverified.")
    if CAPACITY_CANDIDATES.exists():
        candidates = pd.read_csv(CAPACITY_CANDIDATES)
        if not candidates.empty:
            if "qc_status" not in candidates.columns:
                candidates["qc_status"] = "Review"
                candidates["qc_reason"] = "Legacy candidate; quality controls not yet applied"
                candidates["qc_score"] = 0
            review = candidates[candidates["qc_status"].eq("Review")].copy()
            filtered = candidates[candidates["qc_status"].eq("Filtered")].copy()
            a, b, c = st.columns(3)
            a.metric("Total extracted", len(candidates))
            b.metric("Prioritised for review", len(review))
            c.metric("Filtered by QC", len(filtered))
            show_filtered = st.checkbox("Also show filtered candidates", value=False)
            display = candidates if show_filtered else review
            st.dataframe(display, use_container_width=True, hide_index=True, column_config={"document_url": st.column_config.LinkColumn("Source PDF", display_text="Open PDF")})
            st.download_button("Download displayed candidates", display.to_csv(index=False), "capacity_candidates_review.csv", "text/csv")
            if not filtered.empty:
                with st.expander("Why candidates were filtered"):
                    st.dataframe(filtered[["company", "document_title", "page_number", "candidate_mw", "qc_reason", "document_url"]], use_container_width=True, hide_index=True, column_config={"document_url": st.column_config.LinkColumn("Source PDF", display_text="Open PDF")})
        else:
            st.info("No capacity-related text snippets have been extracted yet.")
    else:
        st.info("Candidate extraction file will be created after the next successful workflow run.")
    if CAPACITY_EXTRACTION_LOG.exists():
        st.json(json.loads(CAPACITY_EXTRACTION_LOG.read_text()))

elif page == "Company comparison":
    st.subheader("Peer comparison")
    names = st.multiselect("Select companies", df["company"].tolist(), default=df["company"].head(min(5, len(df))).tolist())
    metric = st.selectbox("Metric", numeric_fields, index=numeric_fields.index("gross_operational_mw"))
    cols = ["company", "segment", metric, "capacity_as_of", "period_end", "source_url"]
    subset = df[df["company"].isin(names)][[c for c in cols if c in df.columns]]
    st.dataframe(subset, use_container_width=True, hide_index=True)
    chart = subset.dropna(subset=[metric])
    if not chart.empty:
        st.plotly_chart(px.bar(chart, x="company", y=metric, title=metric.replace("_", " ").title()), use_container_width=True)
    if metric == "gross_operational_mw":
        st.caption("Capacity dates differ by company. Use the capacity_as_of column and open each source before drawing peer conclusions.")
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
- **Gross operational MW:** full commissioned project capacity, not adjusted for shareholding.
- **Under-construction MW:** shown separately from operational capacity.
- **Awarded / signed-PPA MW:** future capacity with an identifiable award or signed PPA; not counted as operational.
- **Excluded:** bids, tenders, unallocated development pipeline and capacity without a traceable disclosure.
- **Financials:** Yahoo Finance secondary feed; validate consolidated figures and reporting periods against company filings.
- **Capacity:** only project/company rows marked Verified enter the dashboard. Each record retains a source document and reporting date.
- **Comparability:** company scopes differ. Some figures are renewable-only while others cover total generation; reporting dates also differ. Do not compare without checking scope and date.
""")
    st.dataframe(pd.DataFrame({"Field": df.columns}), use_container_width=True, hide_index=True)
