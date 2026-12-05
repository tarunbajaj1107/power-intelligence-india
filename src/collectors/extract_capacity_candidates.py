"""Extract capacity-related text snippets from discovered PDFs for human review.

This is candidate extraction only. It never writes to verified capacity observations.
"""
from __future__ import annotations
import csv, re, json
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from urllib.parse import urlparse
from pypdf import PdfReader
from io import BytesIO

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "data" / "capacity_source_registry.csv"
OUT = ROOT / "data" / "capacity_candidates.csv"
LOG = ROOT / "data" / "capacity_extraction_log.json"
FIELDS = ["company","symbol","document_title","document_url","page_number","matched_text","candidate_mw","candidate_stage","review_status","extracted_at"]
PATTERN = re.compile(r"(?i)(\d[\d,]*(?:\.\d+)?)\s*(GWp?|MWp?|MW|GW)\b")
TERMS = re.compile(r"(?i)capacity|installed|operational|commissioned|under construction|under implementation|pipeline|generation|project")
STAGE_TERMS = [
    (re.compile(r"(?i)under construction|under implementation|under execution"), "under construction"),
    (re.compile(r"(?i)commissioned|operational|installed capacity|in operation"), "operational"),
    (re.compile(r"(?i)awarded|signed PPA|PPA signed"), "awarded / signed PPA"),
]
def to_mw(value, unit):
    n=float(value.replace(",",""))
    return n*1000 if unit.upper().startswith("GW") else n

def fetch_pdf(url):
    req=Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; PowerIntelligenceBot/1.0)"})
    with urlopen(req,timeout=30) as response:
        data=response.read(25_000_000)
        if len(data)>=25_000_000:
            raise ValueError("PDF exceeds 25 MB safety limit")
    return data

def extract():
    docs=[]
    if REGISTRY.exists():
        with REGISTRY.open(newline="",encoding="utf-8") as f:
            docs=list(csv.DictReader(f))
    previous=[]
    if OUT.exists():
        with OUT.open(newline="",encoding="utf-8") as f:
            previous=list(csv.DictReader(f))
    seen={(r["document_url"],r["page_number"],r["matched_text"]) for r in previous}
    added=[]; errors=[]; now=datetime.now(timezone.utc).isoformat()
    for doc in docs:
        url=doc.get("document_url","")
        if not url.lower().split("?")[0].endswith(".pdf"):
            continue
        try:
            reader=PdfReader(BytesIO(fetch_pdf(url)))
            for page_no,page in enumerate(reader.pages, start=1):
                text=page.extract_text() or ""
                if not text or not TERMS.search(text):
                    continue
                for match in PATTERN.finditer(text):
                    start=max(0,match.start()-180); end=min(len(text),match.end()+180)
                    context=" ".join(text[start:end].split())
                    if not TERMS.search(context):
                        continue
                    key=(url,str(page_no),context)
                    if key in seen: continue
                    seen.add(key)
                    value,unit=match.groups()
                    stage="unclear"
                    for regex,label in STAGE_TERMS:
                        if regex.search(context):
                            stage=label; break
                    added.append({
                        "company":doc.get("company",""),"symbol":doc.get("symbol",""),
                        "document_title":doc.get("document_title",""),"document_url":url,
                        "page_number":page_no,"matched_text":context[:1000],
                        "candidate_mw":round(to_mw(value,unit),3),"candidate_stage":stage,
                        "review_status":"Pending","extracted_at":now
                    })
        except Exception as exc:
            errors.append({"company":doc.get("company",""),"url":url,"error":str(exc)[:250]})
    with OUT.open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=FIELDS); writer.writeheader(); writer.writerows(previous+added)
    LOG.write_text(json.dumps({"extracted_at":now,"documents_attempted":len(docs),"new_candidates":len(added),"errors":errors,"policy":"Text snippets are unverified candidates. Never automatically promote to verified capacity."},indent=2))
    print(f"Extracted {len(added)} new capacity candidates; errors={len(errors)}")
if __name__=="__main__": extract()
