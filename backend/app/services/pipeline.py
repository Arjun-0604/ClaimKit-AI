"""Orchestration: document processing and case analysis. Keeps routes thin and logic testable."""
from __future__ import annotations

from pathlib import Path

from app.db.store import Repository
from app.models.schemas import Case, DocType, Document, Fact, utcnow_iso
from app.providers import get_ai
from app.services.classification import classify_document
from app.services.contradictions import detect_contradictions
from app.services.extraction import extract_facts
from app.services.gaps import analyze_gaps, gap_findings
from app.services.pdf_extraction import extract_text
from app.services.timeline import build_timeline


def process_document(doc: Document, data: bytes) -> Document:
    """Extract text (PDF text layer / OCR) and classify. Never raises: failures become document status."""
    doc.status = "processing"
    try:
        ext = Path(doc.filename).suffix.lower()
        result = extract_text(data, ext)
        doc.pages = result.pages
        doc.page_count = len(result.pages)
        doc.text_source = result.source  # type: ignore[assignment]
        if not result.has_text:
            doc.status = "needs_text"
            doc.status_detail = "; ".join(result.warnings) or "No text could be read."
            # Filename-only classification still helps the user.
            doc.doc_type, doc.classification_confidence = classify_document(doc.filename, "")
            return doc
        full = "\n".join(result.pages)
        doc.doc_type, doc.classification_confidence = classify_document(doc.filename, full)
        ai_type = get_ai().classify(doc.filename, full)
        if ai_type:
            try:
                doc.doc_type = DocType(ai_type)
            except ValueError:
                pass
        doc.status = "processed"
        doc.status_detail = "; ".join(result.warnings)
    except Exception as exc:  # noqa: BLE001
        doc.status = "failed"
        doc.status_detail = f"Processing error: {exc}"
    return doc


def run_analysis(repo: Repository, case: Case, re_extract: bool = True) -> dict:
    """(Re)build facts, findings, timeline and gaps for a case.

    re_extract=False keeps the stored ledger (used after a manual correction) and only re-runs verification.
    Manual corrections are always preserved.
    """
    docs = repo.list_documents(case.id)
    docs_by_id = {d.id: d for d in docs}
    warnings: list[str] = []

    if re_extract:
        old = repo.list_facts(case.id)
        manual = [f for f in old if f.extraction_method == "manual" and f.document_id in docs_by_id]
        manual_keys = {(f.document_id, f.field) for f in manual}
        facts: list[Fact] = []
        ai = get_ai()
        for d in docs:
            if d.status != "processed":
                if d.status == "needs_text":
                    warnings.append(f"{d.filename}: no readable text - add text manually or enable OCR/Gemini")
                continue
            new, w = extract_facts(d, ai)
            warnings.extend(w)
            facts.extend(f for f in new if (f.document_id, f.field) not in manual_keys or f.field == "important_statement")
        facts.extend(manual)
    else:
        facts = repo.list_facts(case.id)

    findings = detect_contradictions(case.id, facts, docs_by_id)
    gaps = analyze_gaps(docs)
    findings.extend(gap_findings(case.id, gaps))
    events = build_timeline(case.id, facts, docs_by_id)

    repo.replace_facts(case.id, facts)
    repo.save_analysis(case.id, findings, events, gaps)
    case.status = "analyzed"
    case.last_analyzed_at = utcnow_iso()
    # Fill case header fields from verified facts if the user left them blank.
    for attr, field in (("product_name", "product_name"), ("seller_name", "seller_name")):
        if not getattr(case, attr):
            cand = next((f for f in facts if f.field == field and f.status in {"verified", "user_corrected"}), None)
            if cand:
                setattr(case, attr, cand.value)
    repo.update_case(case)
    return {"facts": len(facts), "findings": len(findings), "events": len(events), "score": gaps.score, "warnings": warnings}
