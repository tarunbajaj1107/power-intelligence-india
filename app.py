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
CAPACITY_REGISTRY = ROOT / "data" / "capacity_source_registry.csv"
CAPACITY_LOG = ROOT / "data" / "capacity_discovery_log.json"
CAPACITY_CANDIDATES = ROOT / "data" / "capacity_candidates.csv"
CAPACITY_EXTRACTION_LOG = ROOT / "data" / "capacity_extraction_log.json"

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

if st.button("Refresh dashboard data"):
    st.cache_data.clear()
    st.rerun()

st.title("⚡ India Power Intelligence")
st.caption("Listed Indian power, generation, renewables, T&D, EPC and equipment peer tracker")

if log.get("refreshed_at"):
    refreshed = datetime.fromisoformat(log["refreshed_at"].replace("Z", "+00:00"))
    st.caption(f"Last automated financial/market refresh: {refreshed.strftime('%d %b %Y, %I:%M %p UTC')} | {log.get('observations_written', 0)} observations | {len(log.get('errors', []))} collection errors")
else:
    st.warning("No automated financial/market refresh log found yet.")

st.warning("Financial and market figures use Yahoo Finance as a secondary source. Capacity figures below come from dated company disclosures or a SEBI-filed prospectus peer table; check source and reporting date before investment use.")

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

pages = ["Market overview", "Capacity tracker", "Disclosure inbox", "PDF extraction candidates", "Company comparison", "Company directory", "Data history", "Methodology"]
page = st.sidebar.radio("Workspace", pages)

numeric_fields = ["gross_operational_mw", "net_sales_cr", "ebitda_cr", "pat_cr", "gross_debt_cr", "net_debt_cr", "net_debt_ebitda", "market_cap_cr"]
for col in numeric_fields:
    if col in df.columns:
        df[col] = pd.to_numeric(df[col], errors="coerce")

if page == "Market overview":
    st.subheader("Market overview")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Companies", len(df))
    c2.metric("With financial data", int(df["net_sales_cr"].notna().sum()))
    c3.metric("With market cap", int(df["market_cap_cr"].notna().sum()))
    c4.metric("With verified capacity", int(df["gross_operational_mw"].notna().sum()))
    st.subheader("Latest financial and market snapshot")
    show_cols = ["company", "segment", "gross_operational_mw", "capacity_as_of", "net_sales_cr", "ebitda_cr", "pat_cr", "net_debt_cr", "net_debt_ebitda", "market_cap_cr", "data_status"]
    st.dataframe(df[[c for c in show_cols if c in df.columns]], use_container_width=True, hide_index=True)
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
