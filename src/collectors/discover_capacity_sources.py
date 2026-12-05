"""Discover new official capacity disclosures for manual/assisted review.

This collector monitors company IR pages and known exchange/government documents.
It records document URLs as PENDING; it never guesses MW or auto-verifies capacity.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "data" / "capacity_source_registry.csv"
LOG = ROOT / "data" / "capacity_discovery_log.json"

SOURCES = [
    {"company": "NTPC", "symbol": "NTPC", "url": "https://ntpc.co.in/investors/annual-reports/2025-26"},
    {"company": "NHPC", "symbol": "NHPC", "url": "https://www.nhpcindia.com/"},
    {"company": "SJVN", "symbol": "SJVN", "url": "https://sjvn.nic.in/index.php/en/annual-report-2025-2026"},
    {"company": "Adani Power", "symbol": "ADANIPOWER", "url": "https://www.adanipower.com/investors"},
    {"company": "Adani Green Energy", "symbol": "ADANIGREEN", "url": "https://www.adanigreenenergy.com/investors"},
    {"company": "JSW Energy", "symbol": "JSWENERGY", "url": "https://www.jswenergy.in/investors"},
    {"company": "Tata Power", "symbol": "TATAPOWER", "url": "https://www.tatapower.com/investor-relations"},
    {"company": "Torrent Power", "symbol": "TORNTPOWER", "url": "https://www.torrentpower.com/investors"},
    {"company": "NLC India", "symbol": "NLCINDIA", "url": "https://www.nlcindia.in/new_website/investors.html"},
    {"company": "ACME Solar Holdings", "symbol": "ACMESOLAR", "url": "https://www.acmesolar.in/investors"},
    {"company": "NTPC Green Energy", "symbol": "NTPCGREEN", "url": "https://www.ngel.in/investors"},
]

KEYWORDS = ("annual report", "investor presentation", "investor update", "quarterly results", "capacity", "results", "integrated report")
DOCUMENT_EXTENSIONS = (".pdf", ".xlsx", ".xls", ".pptx", ".ppt", ".docx", ".doc")
FIELDS = ["company", "symbol", "source_page", "document_title", "document_url", "discovered_at", "review_status", "notes"]

class Links(HTMLParser):
    def __init__(self):
        super().__init__()
        self.links = []
    def handle_starttag(self, tag, attrs):
        if tag.lower() == "a":
            a = dict(attrs)
            href = a.get("href")
            if href:
                self.links.append((href, (a.get("title") or "").strip()))

def fetch(url):
    req = Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; PowerIntelligenceBot/1.0)"})
    with urlopen(req, timeout=25) as response:
        data = response.read(8_000_000)
        ctype = response.headers.get("Content-Type", "")
    return data, ctype

def is_document(url, title):
    # Only actual files enter the disclosure inbox; ignore ordinary HTML navigation links.
    p = urlparse(url).path.lower()
    filename = Path(p).name.replace("%20", " ").lower()
    text = (filename + " " + title).lower()
    return p.endswith(DOCUMENT_EXTENSIONS) and any(k in text for k in KEYWORDS)

def discover():
    now = datetime.now(timezone.utc).isoformat()
    existing = []
    if REGISTRY.exists():
        with REGISTRY.open(newline="", encoding="utf-8") as f:
            existing = list(csv.DictReader(f))
    existing = [r for r in existing if urlparse(r.get("document_url", "")).path.lower().endswith(DOCUMENT_EXTENSIONS)]
    seen = {r.get("document_url", "") for r in existing}
    added, errors = [], []
    for source in SOURCES:
        try:
            data, ctype = fetch(source["url"])
            if "pdf" in ctype.lower() or source["url"].lower().endswith(".pdf"):
                candidates = [(source["url"], source["company"] + " source document")]
            else:
                parser = Links()
                parser.feed(data.decode("utf-8", errors="ignore"))
                candidates = []
                for href, title in parser.links:
                    absolute = urljoin(source["url"], href)
                    if urlparse(absolute).scheme not in ("http", "https"):
                        continue
                    if is_document(absolute, title):
                        candidates.append((absolute, title or Path(urlparse(absolute).path).name or "Disclosure link"))
            for url, title in candidates:
                if url in seen:
                    continue
                seen.add(url)
                added.append({
                    "company": source["company"], "symbol": source["symbol"],
                    "source_page": source["url"], "document_title": title[:300],
                    "document_url": url, "discovered_at": now,
                    "review_status": "Pending", "notes": "Discovered automatically; inspect document and record capacity, stage, reporting date and page before verification."
                })
        except Exception as exc:
            errors.append({"company": source["company"], "url": source["url"], "error": str(exc)[:250]})
    with REGISTRY.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(existing + added)
    LOG.write_text(json.dumps({"discovered_at": now, "sources_checked": len(SOURCES), "new_documents": len(added), "errors": errors, "policy": "Discovery only. No MW is extracted or verified automatically."}, indent=2))
    print(f"Checked {len(SOURCES)} source pages; discovered {len(added)} new documents; errors={len(errors)}")

if __name__ == "__main__":
    discover()
