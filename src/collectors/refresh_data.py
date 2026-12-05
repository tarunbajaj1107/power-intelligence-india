"""Refresh listed-company market and financial indicators from Yahoo Finance.

Yahoo Finance is a secondary convenience source, not an exchange filing. Values are
stored with source URLs and timestamps; missing fields stay blank rather than guessed.
Installed capacity is deliberately not scraped from price-data feeds.
"""
from __future__ import annotations
import json
import time
from datetime import datetime, timezone
from pathlib import Path
import pandas as pd
import yfinance as yf

ROOT = Path(__file__).resolve().parents[2]
CSV = ROOT / "data" / "companies.csv"
HISTORY = ROOT / "data" / "observations.csv"
LOG = ROOT / "data" / "refresh_log.json"

def number(value):
    try:
        n = float(value)
        return n if pd.notna(n) else None
    except (TypeError, ValueError):
        return None

def row_value(frame, candidates):
    if frame is None or frame.empty:
        return None
    idx = {str(x).strip().lower(): x for x in frame.index}
    for candidate in candidates:
        key = candidate.lower()
        if key in idx:
            vals = frame.loc[idx[key]].dropna()
            if not vals.empty:
                return number(vals.iloc[0])
    return None

def refresh():
    companies = pd.read_csv(CSV).fillna("")
    now = datetime.now(timezone.utc).isoformat()
    observations = []
    errors = []
    for i, company in companies.iterrows():
        symbol = str(company.get("nse_symbol", "")).strip()
        if not symbol:
            continue
        ticker_symbol = symbol + ".NS"
        try:
            ticker = yf.Ticker(ticker_symbol)
            info = ticker.get_info()
            q_income = ticker.quarterly_financials
            q_balance = ticker.quarterly_balance_sheet
            market_cap = number(info.get("marketCap"))
            sales = row_value(q_income, ["Total Revenue", "Operating Revenue"])
            ebitda = row_value(q_income, ["EBITDA"])
            pat = row_value(q_income, ["Net Income", "Net Income Common Stockholders"])
            total_debt = row_value(q_balance, ["Total Debt", "Long Term Debt And Capital Lease Obligation"])
            cash = row_value(q_balance, ["Cash And Cash Equivalents", "Cash Cash Equivalents And Short Term Investments"])
            net_debt = total_debt - cash if total_debt is not None and cash is not None else None
            # TTM financials: sum latest four quarterly observations when available.
            def ttm(frame, labels):
                if frame is None or frame.empty:
                    return None
                idx = {str(x).strip().lower(): x for x in frame.index}
                label = next((idx[x.lower()] for x in labels if x.lower() in idx), None)
                if label is None:
                    return None
                vals = pd.to_numeric(frame.loc[label], errors="coerce").dropna().head(4)
                return number(vals.sum()) if len(vals) == 4 else None
            sales_ttm = ttm(q_income, ["Total Revenue", "Operating Revenue"])
            ebitda_ttm = ttm(q_income, ["EBITDA"])
            pat_ttm = ttm(q_income, ["Net Income", "Net Income Common Stockholders"])
            if sales_ttm is not None: sales = sales_ttm
            if ebitda_ttm is not None: ebitda = ebitda_ttm
            if pat_ttm is not None: pat = pat_ttm
            # Yahoo reports INR for Indian listings; convert absolute INR to crore.
            updates = {
                "net_sales_cr": sales / 1e7 if sales is not None else None,
                "ebitda_cr": ebitda / 1e7 if ebitda is not None else None,
                "pat_cr": pat / 1e7 if pat is not None else None,
                "gross_debt_cr": total_debt / 1e7 if total_debt is not None else None,
                "net_debt_cr": net_debt / 1e7 if net_debt is not None else None,
                "market_cap_cr": market_cap / 1e7 if market_cap is not None else None,
            }
            for field, value in updates.items():
                if value is not None:
                    companies.loc[i, field] = round(value, 2)
                    observations.append({"company": company["company"], "symbol": ticker_symbol,
                        "metric": field, "value": round(value, 2), "unit": "INR crore",
                        "source": "Yahoo Finance (secondary)", "source_url": f"https://finance.yahoo.com/quote/{ticker_symbol}/",
                        "captured_at": now, "period": "TTM/latest reported where available"})
            if updates["net_debt_cr"] is not None and updates["ebitda_cr"] not in (None, 0):
                companies.loc[i, "net_debt_ebitda"] = round(updates["net_debt_cr"] / updates["ebitda_cr"], 2)
            companies.loc[i, "data_status"] = "Auto-refreshed; verify against filings"
            companies.loc[i, "source_url"] = f"https://finance.yahoo.com/quote/{ticker_symbol}/"
            time.sleep(1)
        except Exception as exc:
            errors.append({"symbol": ticker_symbol, "error": str(exc)[:300]})
    # Keep capacity blank until a company disclosure is parsed and verified.
    companies.to_csv(CSV, index=False)
    old = pd.read_csv(HISTORY) if HISTORY.exists() else pd.DataFrame()
    new = pd.DataFrame(observations)
    if not new.empty:
        pd.concat([old, new], ignore_index=True).to_csv(HISTORY, index=False)
    LOG.write_text(json.dumps({"refreshed_at": now, "companies_attempted": len(companies),
        "observations_written": len(observations), "errors": errors,
        "note": "Market/financial data is secondary-source automation. Validate with exchange filings."}, indent=2))
    print(f"Refreshed {len(companies)} companies; wrote {len(observations)} observations; errors={len(errors)}")

if __name__ == "__main__":
    refresh()
