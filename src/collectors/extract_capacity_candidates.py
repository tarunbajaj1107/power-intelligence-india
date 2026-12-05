"""Extract capacity disclosures from PDF narrative text and tables.\n\nExtractor revision: table-aware-2026-12-05.

Candidates are never promoted automatically to verified capacity.
"""
from __future__ import annotations
import csv, json, re
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError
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
          "candidate_mw","candidate_stage","capacity_scope","reporting_date",
          "extraction_method","qc_status","qc_score","qc_reason","review_status","extracted_at"]
MAX_PDF_BYTES = 100 * 1024 * 1024
MAX_OCR_PAGES_PER_PDF = 100
OCR_DPI = 180
PATTERN = re.compile(r"(?i)(\d[\d,]*(?:\.\d+)?)\s*(GWp?|MWp?|MW|GW)\b")
TERMS = re.compile(r"(?i)capacity|installed|operational|commissioned|under construction|under implementation|pipeline|generation|project")
STAGE_TERMS = [
 (re.compile(r"(?i)under construction|under implementation|under execution"),"under construction"),
 (re.compile(r"(?i)commissioned|operational|installed capacity|in operation"),"operational"),
 (re.compile(r"(?i)awarded|signed PPA|PPA signed"),"awarded / signed PPA"),
]
NATIONAL = re.compile(r"(?i)rest of india|all[- ]india|across india|india.?s total|national capacity|country.?s capacity|share of electricity generated|share of installed capacity")
EXCLUDE_PATTERNS = [
 (re.compile(r"(?i)projected|projection|potentially|potential capacity|could grow|may reach|expected to reach|scenario indicates|forecast|long[- ]term vision"), "Projection / scenario rather than disclosed capacity"),
 (re.compile(r"(?i)target(?:ed)? to|aim(?:s|ing)? to|aspiration|by 20[3-9][0-9]|by 2100|net zero"), "Future target / dated ambition"),
 (re.compile(r"(?i)bid(?:ding)?|tender(?:ed)?|expression of interest|EoI|unsuccessful bidder"), "Bid / tender activity, not awarded capacity"),
]

def to_mw(value, unit):
    n=float(value.replace(",",""))
    return n*1000 if unit.upper().startswith("GW") else n

def issuer_match(text, company):
    tokens=[x for x in re.split(r"[^A-Za-z0-9]+",(company or "").lower()) if len(x)>2]
    low=(text or "").lower()
    return any(t in low for t in tokens)

def infer_scope(text):
    t=(text or "").lower()
    if re.search(r"renewable|solar|wind|hybrid|storage",t): return "renewable_only"
    if re.search(r"standalone|stand-alone",t): return "standalone"
    if re.search(r"subsidiar|joint venture|\bJV\b|associate",t): return "subsidiary/JV"
    if re.search(r"group|consolidated",t): return "group"
    if re.search(r"project|plant|station",t): return "project"
    return "unclear"

def infer_date(text, title):
    t=" ".join([title or "", text or ""])
    # Annual-report FY titles imply the financial year-end, recorded as title-derived.
    fy=re.search(r"(?i)annual\\s+report.*?\\b(20\\d{2})[-–](\\d{2})\\b", title or "")
    if fy:
        start=int(fy.group(1)); end=int(fy.group(2))
        year=start+1 if end==(start+1)%100 else (2000+end)
        return f"{year:04d}-03-31"
    patterns=[
      r"\b(\d{1,2})[ ./-](Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*[ ,./-]+(20\d{2})\b",
      r"\b(\d{1,2})[./-](\d{1,2})[./-](20\d{2})\b",
      r"\b(20\d{2})-(\d{2})-(\d{2})\b"
    ]
    months={m.lower():i for i,m in enumerate(["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"],1)}
    for p in patterns:
        m=re.search(p,t,re.I)
        if not m: continue
        try:
            if p==patterns[0]: return datetime(int(m.group(3)),months[m.group(2)[:3].lower()],int(m.group(1))).date().isoformat()
            if p==patterns[1]: return datetime(int(m.group(3)),int(m.group(2)),int(m.group(1))).date().isoformat()
            return datetime(int(m.group(1)),int(m.group(2)),int(m.group(3))).date().isoformat()
        except ValueError: pass
    return ""

def classify_stage(text):
    for rx,label in STAGE_TERMS:
        if rx.search(text or ""): return label
    return "unclear"

def qc(row):
    text=(row.get("matched_text") or "").strip()
    company=(row.get("company") or "").strip()
    value=float(row.get("candidate_mw") or 0)
    reasons=[]
    has_issuer=issuer_match(text,company)
    own_asset=bool(re.search(r"(?i)our (?:installed )?capacity|company.?s (?:installed )?capacity|group installed capacity",text))
    # National comparison words in adjacent cells no longer suppress an issuer-labelled table row.
    if NATIONAL.search(text) and not (has_issuer or own_asset):
        reasons.append("National / India-wide statistic without clear issuer-specific row")
    for rx,reason in EXCLUDE_PATTERNS:
        if rx.search(text): reasons.append(reason)
    if value <= 0 or value > 200000: reasons.append("Implausible company/project MW magnitude")
    if not has_issuer and not own_asset: reasons.append("Issuer/group attribution not visible in local snippet")
    if row.get("candidate_stage","unclear")=="unclear": reasons.append("Capacity stage unclear; verify reporting status")
    if reasons:
        hard=any(x!="Capacity stage unclear; verify reporting status" for x in reasons)
        return ("Filtered" if hard else "Review",20 if hard else 55,"; ".join(reasons))
    return ("Review",90 if row.get("extraction_method")=="pdf_table" else 85,
            "Issuer-attributed capacity mention; verify scope, date, stage and JV treatment")

def make_row(doc,url,page_no,text,value,unit,method,now):
    return {"company":doc.get("company",""),"symbol":doc.get("symbol",""),
      "document_title":doc.get("document_title",""),"document_url":url,"page_number":page_no,
      "matched_text":text[:1600],"candidate_mw":round(to_mw(value,unit),3),
      "candidate_stage":classify_stage(text),"capacity_scope":infer_scope(text),
      "reporting_date":infer_date(text,doc.get("document_title","")),
      "extraction_method":method,"review_status":"Pending","extracted_at":now}

def fetch_pdf(url):
    req=Request(url,headers={"User-Agent":"Mozilla/5.0 (compatible; PowerIntelligenceBot/1.3)","Accept":"application/pdf,*/*;q=0.8"})
    with urlopen(req,timeout=60) as response:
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
    if not data.startswith(b"%PDF"): raise ValueError("URL did not return a PDF")
    return data

def page_texts(data):
    reader=PdfReader(BytesIO(data),strict=False)
    visual=fitz.open(stream=data,filetype="pdf")
    ocr_count=0
    for i,page in enumerate(reader.pages):
        txt=page.extract_text() or ""; method="pdf_text"
        if len(txt.strip())<80 and ocr_count<MAX_OCR_PAGES_PER_PDF:
            try:
                pix=visual[i].get_pixmap(dpi=OCR_DPI,alpha=False)
                ocr=pytesseract.image_to_string(Image.open(BytesIO(pix.tobytes("png"))),config="--psm 6")
                if len(ocr.strip())>len(txt.strip()): txt,method=ocr,"ocr"
                ocr_count+=1
            except Exception: pass
        # Extract table rows separately so adjacent national-comparison cells do not contaminate issuer attribution.
        table_rows=[]
        try:
            finder=visual[i].find_tables()
            for table in finder.tables:
                extracted=table.extract() or []
                for ri,cells in enumerate(extracted):
                    row=" | ".join(str(c or "").strip() for c in cells)
                    header=" | ".join(" | ".join(str(c or "").strip() for c in r) for r in extracted[max(0,ri-2):ri])
                    table_rows.append((row,header))
        except Exception: pass
        yield i+1,txt,method,table_rows
    visual.close()

def main():
    docs=[]
    if REGISTRY.exists():
        with REGISTRY.open(newline="",encoding="utf-8") as f: docs=list(csv.DictReader(f))
    previous=[]
    if OUT.exists():
        with OUT.open(newline="",encoding="utf-8") as f: previous=list(csv.DictReader(f))
    rows=[]; seen=set()
    for row in previous:
        status,score,reason=qc(row)
        row.update(qc_status=status,qc_score=score,qc_reason=reason)
        key=(row.get("document_url",""),str(row.get("page_number","")),str(row.get("candidate_mw","")),row.get("matched_text",""))
        if key not in seen: rows.append(row); seen.add(key)
    added=[]; errors=[]; stale=[]; now=datetime.now(timezone.utc).isoformat(); attempted=0
    for doc in docs:
        url=(doc.get("document_url") or "").strip()
        if not url.lower().split("?")[0].endswith(".pdf"): continue
        attempted+=1
        try:
            for page_no,txt,method,table_rows in page_texts(fetch_pdf(url)):
                # Table-first extraction: require an issuer label or a clear issuer-owned capacity heading.
                for row_text,header in table_rows:
                    combined=(header+" | "+row_text).strip(" |")
                    if not TERMS.search(row_text): continue
                    # Attribute only from this row or an explicit issuer-owned capacity label.
                    issuer=issuer_match(row_text,doc.get("company",""))
                    owned=bool(re.search(r"(?i)our (?:installed )?capacity|group installed capacity|installed capacity of (?:the )?(?:company|group)",row_text))
                    if not (issuer or owned): continue
                    # Ignore movement/addition rows: they are not the current installed-capacity stock.
                    if re.search(r"(?i)capacity\\s+(?:added|addition|additions|increase|increased|growth)|increase\\s+in\\s+capacity",row_text):
                        continue
                    label=row_text[:PATTERN.search(row_text).start()] if PATTERN.search(row_text) else row_text
                    is_stock=bool(re.search(r"(?i)installed capacity|operational capacity|capacity in operation|under construction|under implementation|commissioned capacity",label))
                    if not is_stock: continue
                    matches=list(PATTERN.finditer(row_text))
                    # Stock rows with current/prior/change columns: retain current-period value only.
                    if re.search(r"(?i)installed capacity",label) and matches:
                        matches=matches[:1]
                    elif re.search(r"(?i)under construction|under implementation",label) and matches:
                        matches=matches[:1]
                    for m in matches:
                        candidate=make_row(doc,url,page_no,combined,*m.groups(),"pdf_table",now)
                        candidate["candidate_stage"]=classify_stage(row_text)
                        candidate["capacity_scope"]=infer_scope(row_text)
                        candidate["reporting_date"]=infer_date(row_text,doc.get("document_title",""))
                        status,score,reason=qc(candidate); candidate.update(qc_status=status,qc_score=score,qc_reason=reason)
                        key=(url,str(page_no),str(candidate["candidate_mw"]),candidate["matched_text"])
                        if key not in seen: added.append(candidate); rows.append(candidate); seen.add(key)
                # Narrative extraction remains, but excludes table-heavy context when no issuer attribution is present.
                if not txt or not TERMS.search(txt): continue
                flat=" ".join(txt.split())
                for m in PATTERN.finditer(flat):
                    context=flat[max(0,m.start()-220):min(len(flat),m.end()+220)]
                    if not TERMS.search(context): continue
                    candidate=make_row(doc,url,page_no,context,*m.groups(),method,now)
                    status,score,reason=qc(candidate); candidate.update(qc_status=status,qc_score=score,qc_reason=reason)
                    key=(url,str(page_no),str(candidate["candidate_mw"]),candidate["matched_text"])
                    if key not in seen: added.append(candidate); rows.append(candidate); seen.add(key)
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
    review=sum(r["qc_status"]=="Review" for r in rows); filtered=len(rows)-review
    LOG.write_text(json.dumps({"extracted_at":now,"documents_attempted":attempted,
      "new_candidates":len(added),"total_candidates":len(rows),"review_queue":review,
      "filtered_candidates":filtered,"new_table_candidates":sum(r["extraction_method"]=="pdf_table" for r in added),
      "new_ocr_candidates":sum(r["extraction_method"]=="ocr" for r in added),
      "stale_links_removed":len(stale),"stale_urls":stale,"errors":errors,
      "quality_controls":["table-row extraction with issuer attribution","national terms only filter absent issuer-specific evidence",
       "exclude projections, targets and bids","infer scope and reporting date where explicit","flag unclear stage",
       "no automatic promotion to verified"],"limits":{"max_pdf_mb":100,"max_ocr_pages_per_pdf":MAX_OCR_PAGES_PER_PDF,"ocr_dpi":OCR_DPI},
      "policy":"QC prioritises candidate review only. No candidate is automatically promoted to verified capacity."},indent=2))
    print(f"Attempted {attempted} PDFs; added {len(added)}; review queue={review}; filtered={filtered}; errors={len(errors)}")

if __name__=="__main__": main()
