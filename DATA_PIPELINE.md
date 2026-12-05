# Automated data pipeline

## What refreshes automatically
- Weekdays at 02:25 UTC (07:55 IST), GitHub Actions runs `src/collectors/refresh_data.py`.
- The collector retrieves market capitalisation and quarterly financial statement fields exposed by Yahoo Finance for the NSE symbols in `data/companies.csv`.
- Financial statement values are converted from INR to ₹ crore. Where four quarterly observations exist, sales, EBITDA and PAT are summed to a TTM value.
- Each observation is appended to `data/observations.csv`; the current snapshot is written to `data/companies.csv`; run status/errors are recorded in `data/refresh_log.json`.
- Use Actions → Refresh power-sector data → Run workflow to trigger a manual refresh.

## Important limitations
- Yahoo Finance is a secondary, unofficial data interface. It may omit fields, change its schema, return stale values or throttle requests. A blank value means unavailable, not zero.
- The initial refresh does not automate commissioned MW, under-construction MW, pipeline, PPA tariffs or project-level debt. Those require company filings, annual reports and investor presentations, with entity/scope reconciliation. Do not treat platform pipeline as operational capacity.
- Debt/EBITDA is calculated only when both net debt and EBITDA are present. Validate consolidated/standalone scope and accounting periods before using ratios.
- Market cap is date-sensitive; the captured value should be interpreted with the refresh timestamp.
- This is an analytical tracker, not investment advice or a substitute for primary filings.

## Adding companies
Use the NSE trading symbol without the `.NS` suffix in `nse_symbol`. Verify symbol and listing status before adding. Remove spaces and do not add exchange suffixes to the CSV.

## Next reliability upgrade
Replace/augment secondary financial data with NSE/BSE XBRL and company-filed results, then add a reviewed capacity-extraction workflow with source-page citations and confidence labels. Keep raw source observations immutable.
