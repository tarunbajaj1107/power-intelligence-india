"""Extract capacity snippets and apply conservative, explainable quality controls.

All extracted records remain candidates. QC only prioritises or filters them for human review;
it never changes verified capacity observations.
"""
from __future__ import annotations
import csv, json, re
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen
import fitz
import pytesseract
from PIL import Image
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "data" / "capacity_source_registry.csv"
OUT = ROOT / "data" / "capacity_candidates.csv"
LOG = ROOT / "data" / "capacity_extraction_log.json"
FIELDS = ["company","symbol","document_title","document_url","page_number","matched_text",
          "candidate_mw","candidate_stage","extraction_method","qc_status","qc_score",
          "qc_reason","review_status","extracted_at"]
MAX_PDF_BYTES = 100 * 1024 * 1024
MAX_OCR_PAGES_PER_PDF = 100
OCR_DPI = 180
PATTERN = re.compile(r"(?i)(\\d[\\d,]*(?:\\.\\d+)?)\\s*(GWp?|MWp?|MW|GW)\\b")
TERMS = re.compile(r"(?i)capacity|installed|operational|commissioned|under construction|under implementation|pipeline|generation|project")
STAGE_TERMS = [
 (re.compile(r"(?i)under construction|under implementation|under execution"),"under construction"),
 (re.compile(r"(?i)commissioned|operational|installed capacity|in operation"),"operational"),
 (re.compile(r"(?i)awarded|signed PPA|PPA signed"),"awarded / signed PPA"),
]
# These phrases indicate national statistics, scenarios, targets or speculative pipeline,
# not a disclosed company operating/project capacity.
EXCLUDE_PATTERNS = [
 (re.compile(r"(?i)rest of india|all[- ]india|across india|india.?s total|national capacity|country.?s capacity"), "National / India-wide statistic"),
 (re.compile(r"(?i)projected|projection|potentially|potential capacity|could grow|may reach|expected to reach|scenario indicates|forecast|long[- ]term vision"), "Projection / scenario rather than disclosed capacity"),
 (re.compile(r"(?i)target(?:ed)? to|aim(?:s|ing)? to|aspiration|by 20[3-9][0-9]|by 2100|net zero"), "Future target / dated ambition"),
 (re.compile(r"(?i)bid(?:ding)?|tender(?:ed)?|expression of interest|EoI|unsuccessful bidder"), "Bid / tender activity, not awarded capacity"),
 (re.compile(r"(?i)share of electricity generated|share of installed capacity|rest of"), "Peer or national comparison statistic"),
]
def to_mw(value, unit):
    n=float(value.replace(",",""))
    return n*1000 if unit.upper().startswith("GW") else n
def qc(row):
    text=(row.get("matched_text") or "").strip()
    company=(row.get("company") or "").strip()
    value=float(row.get("candidate_mw") or 0)
    reasons=[]
    for rx,reason in EXCLUDE_PATTERNS:
        if rx.search(text): reasons.append(reason)
    if value <= 0 or value > 200000:
        reasons.append("Implausible company/project MW magnitude")
    # A company-specific disclosure should identify the issuer/group or describe its own assets.
    company_tokens=[x for x in re.split(r"[^A-Za-z0-9]+",company.lower()) if len(x)>2]
    has_issuer=any(t in text.lower() for t in company_tokens)
    own_asset=bool(re.search(r"(?i)our (?:installed )?capacity|company.?s (?:installed )?capacity|group installed capacity",text))
    if not has_issuer and not own_asset:
        reasons.append("Issuer/group attribution not visible in local snippet")
    if row.get("candidate_stage","unclear")=="unclear":
        reasons.append("Capacity stage unclear; verify reporting status")
    # Duplicate/ambiguous generic terms are retained only in the filtered review queue.
    if reasons:
        hard=any(x!="Capacity stage unclear; verify reporting status" for x in reasons)
        return ("Filtered" if hard else "Review", 20 if hard else 55, "; ".join(reasons))
    return ("Review", 85, "Issuer-attributed capacity mention; verify scope, date, stage and JV treatment")
def fetch_pdf(url):
    req=Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; PowerIntelligenceBot/1.2)","Accept":"application/pdf,*/*;q=0.8"})
    with urlopen(req,timeout=60) as response:
        ctype=response.headers.get("Content-Type","").lower()
        length=response.headers.get("Content-Length")
        if length and int(length)>MAX_PDF_BYTES: raise ValueError("PDF exceeds 100 MB limit")
        chunks=[]; total=0
        while True:
            chunk=response.read(1024*1024)
            if not chunk: break
            total+=len(chunk)
            if total>MAX_PDF_BYTES: raise ValueError("PDF exceeds 100 MB limit")
            chunks.append(chunk)
    data=b"".join(chunks)
    if not data.startswith(b"%PDF") and "pdf" not in ctype: raise ValueError("URL did not return a PDF")
    return data
def page_texts(data):
    reader=PdfReader(BytesIO(data),strict=False)
    try: visual=fitz.open(stream=data,filetype="pdf")
    except Exception: visual=None
    ocr_count=0
    for i,page in enumerate(reader.pages):
        txt=page.extract_text() or ""; method="pdf_text"
        if len(txt.strip())<80 and visual is not None and ocr_count<MAX_OCR_PAGES_PER_PDF:
            try:
                pix=visual[i].get_pixmap(dpi=OCR_DPI,alpha=False)
                ocr=pytesseract.image_to_string(Image.open(BytesIO(pix.tobytes("png"))),config="--psm 6")
                if len(ocr.strip())>len(txt.strip()): txt,method=ocr,"ocr"
                ocr_count+=1
            except Exception: pass
        yield i+1,txt,method
    if visual is not None: visual.close()
def main():
    docs=[]
    if REGISTRY.exists():
        with REGISTRY.open(newline="",encoding="utf-8") as f: docs=list(csv.DictReader(f))
    previous=[]
    if OUT.exists():
        with OUT.open(newline="",encoding="utf-8") as f: previous=list(csv.DictReader(f))
    # Re-QC historical rows too, so the dashboard improves immediately on the next run.
    rows=[]
    seen=set()
    for row in previous:
        status,score,reason=qc(row)
        row.update(qc_status=status,qc_score=score,qc_reason=reason)
        key=(row.get("document_url",""),str(row.get("page_number","")),str(row.get("candidate_mw","")),row.get("matched_text",""))
        if key not in seen: rows.append(row); seen.add(key)
    added=[]; errors=[]; stale=[]
    now=datetime.now(timezone.utc).isoformat(); attempted=0
    for doc in docs:
        url=(doc.get("document_url") or "").strip()
        if not url.lower().split("?")[0].endswith(".pdf"): continue
        attempted+=1
        try:
            for page_no,txt,method in page_texts(fetch_pdf(url)):
                if not txt or not TERMS.search(txt): continue
                flat=" ".join(txt.split())
                for m in PATTERN.finditer(flat):
                    context=flat[max(0,m.start()-220):min(len(flat),m.end()+220)]
                    if not TERMS.search(context): continue
                    value,unit=m.groups()
                    stage="unclear"
                    for rx,label in STAGE_TERMS:
                        if rx.search(context): stage=label; break
                    row={"company":doc.get("company",""),"symbol":doc.get("symbol",""),
                         "document_title":doc.get("document_title",""),"document_url":url,
                         "page_number":page_no,"matched_text":context[:1200],
                         "candidate_mw":round(to_mw(value,unit),3),"candidate_stage":stage,
                         "extraction_method":method,"review_status":"Pending","extracted_at":now}
                    status,score,reason=qc(row)
                    row.update(qc_status=status,qc_score=score,qc_reason=reason)
                    key=(url,str(page_no),str(row["candidate_mw"]),row["matched_text"])
                    if key not in seen: added.append(row); rows.append(row); seen.add(key)
        except HTTPError as exc:
            if exc.code in (404,410): stale.append(url)
            errors.append({"company":doc.get("company",""),"url":url,"error":f"HTTP {exc.code}: {exc.reason}"[:250]})
        except Exception as exc:
            errors.append({"company":doc.get("company",""),"url":url,"error":str(exc)[:250]})
    with OUT.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=FIELDS); w.writeheader(); w.writerows(rows)
    if stale and REGISTRY.exists():
        stale_set=set(stale); kept=[r for r in docs if r.get("document_url") not in stale_set]
        with REGISTRY.open("w",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,fieldnames=list(docs[0].keys()) if docs else []); w.writeheader(); w.writerows(kept)
    review=sum(r["qc_status"]=="Review" for r in rows)
    filtered=len(rows)-review
    LOG.write_text(json.dumps({"extracted_at":now,"documents_attempted":attempted,
      "new_candidates":len(added),"total_candidates":len(rows),"review_queue":review,
      "filtered_candidates":filtered,"new_ocr_candidates":sum(r["extraction_method"]=="ocr" for r in added),
      "stale_links_removed":len(stale),"stale_urls":stale,"errors":errors,
      "quality_controls":["exclude national/all-India statistics","exclude projections, targets and scenarios",
       "exclude bids/tenders","flag implausible MW values","require issuer attribution in local snippet",
       "flag unclear capacity stage","deduplicate by source/page/value/snippet"],
      "limits":{"max_pdf_mb":100,"max_ocr_pages_per_pdf":MAX_OCR_PAGES_PER_PDF,"ocr_dpi":OCR_DPI},
      "policy":"QC prioritises candidate review only. No candidate is automatically promoted to verified capacity."},indent=2))
    print(f"Attempted {attempted} PDFs; added {len(added)}; review queue={review}; filtered={filtered}; errors={len(errors)}")
if __name__=="__main__": main()
