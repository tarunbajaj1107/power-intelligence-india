"""Extract capacity-related snippets from official PDFs for human review.

Supports large PDFs (bounded download), text PDFs, and scanned pages via Tesseract OCR.
Candidates remain unverified and never update capacity_observations.csv.
"""
from __future__ import annotations

import csv
import json
import re
from datetime import datetime, timezone
from io import BytesIO
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

import fitz  # PyMuPDF
import pytesseract
from PIL import Image
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = ROOT / "data" / "capacity_source_registry.csv"
OUT = ROOT / "data" / "capacity_candidates.csv"
LOG = ROOT / "data" / "capacity_extraction_log.json"
FIELDS = ["company", "symbol", "document_title", "document_url", "page_number",
          "matched_text", "candidate_mw", "candidate_stage", "extraction_method",
          "review_status", "extracted_at"]

# Limit memory/network usage while accommodating large annual reports.
MAX_PDF_BYTES = 100 * 1024 * 1024
MAX_OCR_PAGES_PER_PDF = 100
OCR_DPI = 180

PATTERN = re.compile(r"(?i)(\d[\d,]*(?:\.\d+)?)\s*(GWp?|MWp?|MW|GW)\b")
TERMS = re.compile(
    r"(?i)capacity|installed|operational|commissioned|under construction|"
    r"under implementation|pipeline|generation|project"
)
STAGE_TERMS = [
    (re.compile(r"(?i)under construction|under implementation|under execution"), "under construction"),
    (re.compile(r"(?i)commissioned|operational|installed capacity|in operation"), "operational"),
    (re.compile(r"(?i)awarded|signed PPA|PPA signed"), "awarded / signed PPA"),
]


def to_mw(value: str, unit: str) -> float:
    number = float(value.replace(",", ""))
    return number * 1000 if unit.upper().startswith("GW") else number


def fetch_pdf(url: str) -> bytes:
    request = Request(url, headers={
        "User-Agent": "Mozilla/5.0 (compatible; PowerIntelligenceBot/1.1)",
        "Accept": "application/pdf,*/*;q=0.8",
    })
    with urlopen(request, timeout=60) as response:
        content_type = response.headers.get("Content-Type", "").lower()
        content_length = response.headers.get("Content-Length")
        if content_length and int(content_length) > MAX_PDF_BYTES:
            raise ValueError(f"PDF exceeds {MAX_PDF_BYTES // (1024 * 1024)} MB limit")
        chunks = []
        total = 0
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            total += len(chunk)
            if total > MAX_PDF_BYTES:
                raise ValueError(f"PDF exceeds {MAX_PDF_BYTES // (1024 * 1024)} MB limit")
            chunks.append(chunk)
    data = b"".join(chunks)
    if not data.startswith(b"%PDF") and "pdf" not in content_type:
        raise ValueError(f"URL did not return a PDF (Content-Type: {content_type or 'unknown'})")
    return data


def page_texts(pdf_bytes: bytes):
    """Yield (1-based page, text, extraction method); OCR only sparse text pages."""
    reader = PdfReader(BytesIO(pdf_bytes), strict=False)
    try:
        visual_doc = fitz.open(stream=pdf_bytes, filetype="pdf")
    except Exception:
        visual_doc = None

    ocr_used = 0
    for index, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        method = "pdf_text"
        if len(text.strip()) < 80 and visual_doc is not None and ocr_used < MAX_OCR_PAGES_PER_PDF:
            try:
                pix = visual_doc[index].get_pixmap(dpi=OCR_DPI, alpha=False)
                image = Image.open(BytesIO(pix.tobytes("png")))
                ocr_text = pytesseract.image_to_string(image, config="--psm 6")
                if len(ocr_text.strip()) > len(text.strip()):
                    text, method = ocr_text, "ocr"
                ocr_used += 1
            except Exception:
                # Keep text extraction result; a single bad page must not fail the PDF.
                pass
        yield index + 1, text, method
    if visual_doc is not None:
        visual_doc.close()


def extract():
    docs = []
    if REGISTRY.exists():
        with REGISTRY.open(newline="", encoding="utf-8") as file:
            docs = list(csv.DictReader(file))

    previous = []
    if OUT.exists():
        with OUT.open(newline="", encoding="utf-8") as file:
            previous = list(csv.DictReader(file))
    seen = {(row.get("document_url", ""), str(row.get("page_number", "")),
             row.get("matched_text", "")) for row in previous}

    added, errors, stale_urls = [], [], []
    attempted = 0
    now = datetime.now(timezone.utc).isoformat()

    for doc in docs:
        url = (doc.get("document_url") or "").strip()
        if not url.lower().split("?")[0].endswith(".pdf"):
            continue
        attempted += 1
        try:
            pdf_bytes = fetch_pdf(url)
            for page_no, page_text, method in page_texts(pdf_bytes):
                if not page_text or not TERMS.search(page_text):
                    continue
                # Flatten whitespace while preserving a useful local context around each match.
                flat = " ".join(page_text.split())
                for match in PATTERN.finditer(flat):
                    start = max(0, match.start() - 220)
                    end = min(len(flat), match.end() + 220)
                    context = flat[start:end]
                    if not TERMS.search(context):
                        continue
                    key = (url, str(page_no), context)
                    if key in seen:
                        continue
                    seen.add(key)
                    value, unit = match.groups()
                    stage = "unclear"
                    for regex, label in STAGE_TERMS:
                        if regex.search(context):
                            stage = label
                            break
                    added.append({
                        "company": doc.get("company", ""),
                        "symbol": doc.get("symbol", ""),
                        "document_title": doc.get("document_title", ""),
                        "document_url": url,
                        "page_number": page_no,
                        "matched_text": context[:1200],
                        "candidate_mw": round(to_mw(value, unit), 3),
                        "candidate_stage": stage,
                        "extraction_method": method,
                        "review_status": "Pending",
                        "extracted_at": now,
                    })
        except HTTPError as exc:
            if exc.code in (404, 410):
                stale_urls.append(url)
            errors.append({"company": doc.get("company", ""), "url": url,
                           "error": f"HTTP {exc.code}: {exc.reason}"[:250]})
        except (URLError, TimeoutError, ValueError, Exception) as exc:
            errors.append({"company": doc.get("company", ""), "url": url,
                           "error": str(exc)[:250]})

    with OUT.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=FIELDS)
        writer.writeheader()
        writer.writerows(previous + added)

    # Remove only confirmed 404/410 links. The discovery job will re-scan the IR page.
    if stale_urls and REGISTRY.exists():
        stale = set(stale_urls)
        kept = [row for row in docs if row.get("document_url") not in stale]
        with REGISTRY.open("w", newline="", encoding="utf-8") as file:
            writer = csv.DictWriter(file, fieldnames=list(docs[0].keys()) if docs else [])
            writer.writeheader()
            writer.writerows(kept)

    LOG.write_text(json.dumps({
        "extracted_at": now,
        "documents_attempted": attempted,
        "new_candidates": len(added),
        "ocr_candidates": sum(1 for row in added if row["extraction_method"] == "ocr"),
        "stale_links_removed": len(stale_urls),
        "stale_urls": stale_urls,
        "errors": errors,
        "limits": {"max_pdf_mb": MAX_PDF_BYTES // (1024 * 1024),
                   "max_ocr_pages_per_pdf": MAX_OCR_PAGES_PER_PDF,
                   "ocr_dpi": OCR_DPI},
        "policy": "Candidates are unverified snippets. Never automatically promote to verified capacity.",
    }, indent=2))
    print(f"Attempted {attempted} PDFs; added {len(added)} candidates; "
          f"OCR candidates={sum(1 for row in added if row['extraction_method'] == 'ocr')}; "
          f"errors={len(errors)}; stale links removed={len(stale_urls)}")


if __name__ == "__main__":
    extract()
