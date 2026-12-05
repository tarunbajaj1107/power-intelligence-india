# India Power Intelligence

A public-facing Streamlit MVP for comparing listed Indian power-sector companies.

## Run locally
```bash
pip install -r requirements.txt
streamlit run app.py
```

## Deploy free with Streamlit Community Cloud
1. Sign in at https://share.streamlit.io/
2. Deploy this GitHub repository.
3. Select `app.py` as the app entry point.

## Data quality
The CSV is a starter universe only. Symbols, listing status, business classification and peer relevance must be validated before analytical use. Financial and capacity values are intentionally blank. Populate only from dated primary disclosures and retain source URLs and period ends.

## Current scope
- Market overview
- Company comparison and CSV export
- Company directory
- CSV template download
- Methodology and data dictionary

Uploads in the current app are session-only. Persistent updates require committing an approved CSV to `data/companies.csv`.
