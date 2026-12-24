"""REST API. Every route resolves the current user and only touches that user's data."""
from __future__ import annotations

from pathlib import Path
import threading

from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status

from app.core.config import BACKEND_DIR, settings
from app.core.security import CurrentUser, get_current_user, safe_filename, sha256_bytes, validate_upload
from app.db.store import Repository, get_repo
from app.models.schemas import Case, CaseCreate, Document, DocumentTextUpdate, Fact, FactCorrection, new_id
from app.providers import get_ai, get_ocr, get_storage
from app.services.pipeline import process_document, run_analysis
from app.services.report import build_report_model, render_pdf, tamil_font_available
from app.services.validation import normalize_value, TYPED_FIELDS

router = APIRouter(prefix="/api")

_MIME = {".pdf": "application/pdf", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
DEMO_DIR = BACKEND_DIR.parent / "sample_documents" / "demo_case"
DEMO_TITLE = "NovaBook X14 warranty dispute (demo)"
_demo_lock = threading.Lock()


# ---- helpers ----------------------------------------------------------------------------------------------
def _case_or_404(repo: Repository, case_id: str, user: CurrentUser) -> Case:
    case = repo.get_case(case_id, user.id)
    if not case:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Case not found")
    return case


def _doc_public(d: Document) -> dict:
    out = d.model_dump(exclude={"pages", "stored_path"})
    out["text_preview"] = (d.pages[0][:200] if d.pages else "")
    return out


# ---- meta -------------------------------------------------------------------------------------------------------
@router.get("/health")
def health() -> dict:
    ai, ocr = get_ai(), get_ocr()
    return {
        "status": "ok",
        "auth": "supabase-jwt" if settings.supabase_jwt_secret else "demo-mode",
        "ai_provider": ai.name, "ai_available": ai.available(),
        "ocr_provider": ocr.name, "ocr_available": ocr.available(),
        "tamil_pdf_font": tamil_font_available(),
        "max_upload_mb": settings.max_upload_mb,
    }


@router.get("/me")
def me(user: CurrentUser = Depends(get_current_user)) -> dict:
    return {"id": user.id, "email": user.email, "demo": user.demo}


# ---- cases ---------------------------------------------------------------------------------------------------------
@router.post("/cases", status_code=201)
def create_case(body: CaseCreate, user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> Case:
    return repo.create_case(Case(user_id=user.id, **body.model_dump()))


@router.get("/cases")
def list_cases(user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> list[dict]:
    out = []
    for c in repo.list_cases(user.id):
        gaps = repo.get_gaps(c.id)
        out.append({**c.model_dump(), "document_count": len(repo.list_documents(c.id)), "finding_count": len([f for f in repo.list_findings(c.id) if f.type != "missing_evidence"]),
                    "score": gaps.score if gaps else None})
    return out


@router.get("/cases/{case_id}")
def get_case(case_id: str, user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> dict:
    case = _case_or_404(repo, case_id, user)
    return {"case": case, "documents": [_doc_public(d) for d in repo.list_documents(case_id)]}


@router.delete("/cases/{case_id}", status_code=204)
def delete_case(case_id: str, user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> Response:
    _case_or_404(repo, case_id, user)
    for d in repo.delete_case(case_id, user.id):
        get_storage().delete(d.stored_path)
    return Response(status_code=204)


@router.get("/dashboard")
def dashboard(user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> dict:
    cases = repo.list_cases(user.id)
    docs = [d for c in cases for d in repo.list_documents(c.id)]
    findings = [f for c in cases for f in repo.list_findings(c.id)]
    gaps = [repo.get_gaps(c.id) for c in cases]
    pending = sum(1 for g in gaps if g for i in g.items if i.status == "missing")
    return {
        "total_cases": len(cases),
        "documents_processed": len([d for d in docs if d.status == "processed"]),
        "documents_total": len(docs),
        "evidence_findings": len([f for f in findings if f.type not in {"missing_evidence"}]),
        "contradictions": len([f for f in findings if f.severity == "high"]),
        "pending_evidence": pending,
        "recent_cases": [{"id": c.id, "title": c.title, "status": c.status, "created_at": c.created_at} for c in cases[:5]],
        "status_breakdown": {s: len([c for c in cases if c.status == s]) for s in ("open", "analyzed", "report_ready")},
    }


# ---- documents -------------------------------------------------------------------------------------------------------
@router.post("/cases/{case_id}/documents", status_code=201)
async def upload_documents(case_id: str, files: list[UploadFile] = File(...), user: CurrentUser = Depends(get_current_user),
                           repo: Repository = Depends(get_repo)) -> dict:
    case = _case_or_404(repo, case_id, user)
    existing = repo.list_documents(case_id)
    if len(existing) + len(files) > settings.max_files_per_case:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"A case can hold at most {settings.max_files_per_case} documents")
    storage = get_storage()
    saved, rejected = [], []
    for up in files:
        data = await up.read(settings.max_upload_bytes + 1)
        name = safe_filename(up.filename or "document")
        try:
            ext = validate_upload(name, data)
        except HTTPException as exc:
            rejected.append({"filename": name, "reason": exc.detail})
            continue
        doc = Document(case_id=case.id, user_id=user.id, filename=name, stored_path="", mime_type=_MIME[ext], size_bytes=len(data), sha256=sha256_bytes(data))
        doc.stored_path = storage.save(user.id, case.id, doc.id, name, data)
        doc = process_document(doc, data)
        repo.add_document(doc)
        saved.append(_doc_public(doc))
    if saved and case.status != "open":
        case.status = "open"  # new evidence -> needs re-analysis
        repo.update_case(case)
    return {"documents": saved, "rejected": rejected}


@router.get("/cases/{case_id}/documents")
def list_documents(case_id: str, user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> list[dict]:
    _case_or_404(repo, case_id, user)
    return [_doc_public(d) for d in repo.list_documents(case_id)]


@router.get("/documents/{doc_id}/file")
def get_document_file(doc_id: str, user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> Response:
    doc = repo.get_document(doc_id, user.id)
    if not doc:
        raise HTTPException(404, "Document not found")
    data = get_storage().load(doc.stored_path)
    return Response(content=data, media_type=doc.mime_type, headers={"Content-Disposition": f'inline; filename="{doc.filename}"', "X-Content-Type-Options": "nosniff"})


@router.get("/documents/{doc_id}/text")
def get_document_text(doc_id: str, user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> dict:
    doc = repo.get_document(doc_id, user.id)
    if not doc:
        raise HTTPException(404, "Document not found")
    facts = [f for f in repo.list_facts(doc.case_id) if f.document_id == doc.id]
    return {"document": _doc_public(doc), "pages": doc.pages, "facts": facts}


@router.put("/documents/{doc_id}/text")
def set_document_text(doc_id: str, body: DocumentTextUpdate, user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> dict:
    """Manual transcription for scans when OCR/AI is unavailable. Source file and hash are unchanged."""
    from app.services.classification import classify_document

    doc = repo.get_document(doc_id, user.id)
    if not doc:
        raise HTTPException(404, "Document not found")
    doc.pages = [p for p in body.pages]
    doc.page_count = len(doc.pages)
    doc.text_source = "manual"
    doc.status = "processed"
    doc.status_detail = "Text entered manually by the user"
    if body.doc_type:
        doc.doc_type, doc.classification_confidence = body.doc_type, 1.0
    else:
        doc.doc_type, doc.classification_confidence = classify_document(doc.filename, "\n".join(doc.pages))
    repo.update_document(doc)
    return _doc_public(doc)


@router.patch("/documents/{doc_id}/type")
def set_document_type(doc_id: str, doc_type: str = Query(...), user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> dict:
    from app.models.schemas import DocType

    doc = repo.get_document(doc_id, user.id)
    if not doc:
        raise HTTPException(404, "Document not found")
    try:
        doc.doc_type = DocType(doc_type)
    except ValueError:
        raise HTTPException(422, "Unknown document type")
    doc.classification_confidence = 1.0
    repo.update_document(doc)
    return _doc_public(doc)


@router.delete("/documents/{doc_id}", status_code=204)
def delete_document(doc_id: str, user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> Response:
    doc = repo.delete_document(doc_id, user.id)
    if not doc:
        raise HTTPException(404, "Document not found")
    get_storage().delete(doc.stored_path)
    return Response(status_code=204)


# ---- analysis ---------------------------------------------------------------------------------------------------------------
@router.post("/cases/{case_id}/analyze")
def analyze(case_id: str, user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> dict:
    case = _case_or_404(repo, case_id, user)
    if not repo.list_documents(case_id):
        raise HTTPException(400, "Upload at least one document first")
    return run_analysis(repo, case, re_extract=True)


@router.get("/cases/{case_id}/facts")
def list_facts(case_id: str, user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> list[Fact]:
    _case_or_404(repo, case_id, user)
    return repo.list_facts(case_id)


@router.patch("/facts/{fact_id}")
def correct_fact(fact_id: str, body: FactCorrection, user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> dict:
    """Manual correction. The original supporting text and page stay attached; verification is re-run."""
    fact = repo.get_fact(fact_id)
    if not fact or not repo.get_case(fact.case_id, user.id):
        raise HTTPException(404, "Fact not found")
    value = body.value.strip()
    norm = normalize_value(fact.field, value) if fact.field in TYPED_FIELDS else None
    if fact.field in TYPED_FIELDS and norm is None:
        raise HTTPException(422, f"'{value}' is not a valid value for {fact.field.replace('_', ' ')}")
    try:
        updated = Fact(**{**fact.model_dump(), "value": value, "normalized_value": norm, "extraction_method": "manual", "status": "user_corrected", "confidence": 1.0})
    except ValueError as exc:
        raise HTTPException(422, str(exc))
    repo.update_fact(updated)
    case = repo.get_case(fact.case_id, user.id)
    assert case
    result = run_analysis(repo, case, re_extract=False)
    return {"fact": repo.get_fact(fact_id), "analysis": result}


@router.get("/cases/{case_id}/findings")
def list_findings(case_id: str, user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> list:
    _case_or_404(repo, case_id, user)
    return repo.list_findings(case_id)


@router.get("/cases/{case_id}/timeline")
def get_timeline(case_id: str, user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> list:
    _case_or_404(repo, case_id, user)
    return repo.list_events(case_id)


@router.get("/cases/{case_id}/gaps")
def get_gaps(case_id: str, user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)):
    _case_or_404(repo, case_id, user)
    gaps = repo.get_gaps(case_id)
    if not gaps:
        from app.services.gaps import analyze_gaps

        gaps = analyze_gaps(repo.list_documents(case_id))
    return gaps


@router.get("/cases/{case_id}/summary")
def get_case_summary(case_id: str, user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> dict:
    """Grounded English-only executive summary with verifiable trust metrics."""
    case = _case_or_404(repo, case_id, user)
    gaps = repo.get_gaps(case.id)
    if not gaps:
        raise HTTPException(409, "Run the analysis before generating a summary")
    facts = repo.list_facts(case.id)
    findings = repo.list_findings(case.id)
    events = repo.list_events(case.id)

    grounded = [f for f in facts if f.char_start is not None and f.char_end is not None]
    verified = [f for f in facts if f.status in {"verified", "user_corrected"}]
    unverified = [f for f in facts if f.status == "unverified"]
    seller_claims = [f for f in facts if f.status == "seller_claim"]
    user_claims = [f for f in facts if f.status == "user_claim"]
    contradictions = [f for f in findings if f.type != "missing_evidence" and f.severity == "high"]
    missing = [i for i in gaps.items if i.status == "missing"]

    trust = {
        "facts_total": len(facts),
        "facts_grounded": len(grounded),
        "facts_verified": len(verified),
        "unverified_count": len(unverified),
        "seller_claim_count": len(seller_claims),
        "user_claim_count": len(user_claims),
        "contradiction_count": len(contradictions),
        "readiness_score": gaps.score,
    }

    ai = get_ai()
    ai_summary = ai.summarize_case(
        case.title,
        [f.model_dump() for f in facts],
        [f.model_dump() for f in findings],
        [e.model_dump() for e in events],
        gaps.model_dump(),
    )
    if ai_summary:
        return {"source": ai.name, **ai_summary, "trust": trust}

    # Deterministic offline English fallback (never invents anything outside the verified ledger).
    status_breakdown = (
        f"({len(verified)} verified, {len(user_claims) + len(seller_claims)} party claims, "
        f"{len(unverified)} unverified)"
    )
    if contradictions:
        headline = f"{len(contradictions)} contradiction(s) detected against source records"
        exec_text = (
            f"{len(grounded)} of {len(facts)} extracted facts are source-grounded {status_breakdown} "
            f"for {case.title}. {len(contradictions)} high-severity contradiction(s) were flagged where "
            "statements conflict with primary records."
        )
    else:
        headline = "No high-severity contradictions detected across uploaded records"
        exec_text = (
            f"{len(grounded)} of {len(facts)} extracted facts are source-grounded {status_breakdown} "
            f"for {case.title}. Current documentation completeness score is {gaps.score}/100."
        )

    next_steps = [f"Upload {i.label.lower()}: {i.suggestion}" if i.suggestion else f"Upload {i.label.lower()}." for i in missing[:3]]
    if not next_steps:
        next_steps = ["Export the source-linked Evidence Report PDF for your dispute submission."]

    return {
        "source": "rules",
        "headline": headline,
        "executive_summary": exec_text,
        "key_contradictions": [f"{f.title}: {f.explanation}" for f in contradictions],
        "recommended_next_steps": next_steps,
        "cited_fact_ids": sorted({fid for f in contradictions for fid in f.fact_ids}),
        "unverified_citations_dropped": 0,
        "grounding_verified": True,
        "trust": trust,
    }


# ---- report ---------------------------------------------------------------------------------------------------------------------
def _report_model(repo: Repository, case: Case, lang: str, redact: bool) -> dict:
    if not repo.get_gaps(case.id):
        raise HTTPException(409, "Run the analysis before generating a report")
    return build_report_model(case, repo.list_documents(case.id), repo.list_facts(case.id), repo.list_findings(case.id), repo.list_events(case.id),
                              repo.get_gaps(case.id), lang=lang, do_redact=redact)  # type: ignore[arg-type]


@router.get("/cases/{case_id}/report")
def report_preview(case_id: str, lang: str = Query("en", pattern="^(en|ta|both)$"), redact: bool = False,
                   user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> dict:
    return _report_model(repo, _case_or_404(repo, case_id, user), lang, redact)


@router.get("/cases/{case_id}/report.pdf")
def report_pdf(case_id: str, lang: str = Query("en", pattern="^(en|ta|both)$"), redact: bool = False,
               user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> Response:
    case = _case_or_404(repo, case_id, user)
    pdf = render_pdf(_report_model(repo, case, lang, redact))
    if case.status == "analyzed":
        case.status = "report_ready"
        repo.update_case(case)
    name = safe_filename(f"ClaimKit-Report-{case.title}.pdf").replace(" ", "_")
    return Response(content=pdf, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ---- demo case ----------------------------------------------------------------------------------------------------------------------
@router.post("/demo/load", status_code=201)
def load_demo(user: CurrentUser = Depends(get_current_user), repo: Repository = Depends(get_repo)) -> dict:
    """Create or reuse the current user's fictional NovaBook X14 demo case without creating duplicates."""
    with _demo_lock:
        existing = next(
            (c for c in repo.list_cases(user.id) if c.title == DEMO_TITLE),
            None,
        )
        if existing and repo.list_documents(existing.id) and repo.get_gaps(existing.id):
            facts = repo.list_facts(existing.id)
            findings = repo.list_findings(existing.id)
            events = repo.list_events(existing.id)
            gaps = repo.get_gaps(existing.id)
            return {
                "case_id": existing.id,
                "reused": True,
                "analysis": {
                    "facts": len(facts),
                    "findings": len(findings),
                    "events": len(events),
                    "score": gaps.score if gaps else 0,
                    "warnings": [],
                },
            }

        files = sorted(DEMO_DIR.glob("*.pdf"))
        if not files:
            raise HTTPException(500, f"Demo documents not found in {DEMO_DIR}. Run scripts/generate_sample_documents.py")
        case = existing or repo.create_case(
            Case(user_id=user.id, title=DEMO_TITLE, description="Fictional demo case with synthetic documents.")
        )
        storage = get_storage()
        if not repo.list_documents(case.id):
            for path in files:
                data = path.read_bytes()
                doc = Document(case_id=case.id, user_id=user.id, filename=path.name, stored_path="", mime_type="application/pdf", size_bytes=len(data), sha256=sha256_bytes(data))
                doc.stored_path = storage.save(user.id, case.id, doc.id, path.name, data)
                repo.add_document(process_document(doc, data))
        result = run_analysis(repo, case, re_extract=True)
        return {"case_id": case.id, "reused": False, "analysis": result}


__all__ = ["router", "Path", "new_id"]
