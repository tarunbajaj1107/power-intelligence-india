# India Power Intelligence

A public-facing Streamlit dashboard for comparing listed Indian power-sector companies.

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Deploy free with Streamlit Community Cloud
1. Sign in at https://share.streamlit.io/
2. Deploy this GitHub repository.
3. Select `app.py` as the app entry point.

## Capacity methodology
The primary capacity measure is **gross installed operational MW**: the full commissioned capacity of a project, without adjusting for the listed company's ownership percentage. Under-construction and awarded/signed-PPA capacity are shown separately and are never added to operational MW.

Project-level capacity records belong in `data/capacity_observations.csv`. Each row must include a source URL, reporting date, project and stage. Only records marked `Verified` appear in capacity totals. Bids, tenders and unallocated development pipeline are excluded.

The current capacity file is an empty schema, not a claim that any company has zero capacity. Capacity extraction from disclosures is not yet automated; do not mark a record Verified without checking the underlying company filing or investor presentation.

## Financial data quality
Financial and market indicators currently use Yahoo Finance as a secondary convenience feed. Validate them against company filings and exchange disclosures before investment use. Missing values should remain blank.

## Current scope
- Market overview and peer comparison
- Gross capacity tracker with source-backed project-level audit trail
- Company directory and data history
- Methodology and CSV exports
