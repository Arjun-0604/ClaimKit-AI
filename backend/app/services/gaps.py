"""Evidence gap analysis and the documentation completeness score."""
from __future__ import annotations

from app.models.schemas import DocType, Document, Finding, GapItem, GapPageRef, GapReport, new_id
from app.services.classification import detect_evidence_sections

# key, label, weight, doc types that satisfy it, suggestion when missing
_REQUIRED: list[tuple[str, str, int, set[DocType], str]] = [
    ("invoice", "Purchase invoice", 25, {DocType.invoice}, "Upload the original invoice or order confirmation showing product, seller, date and amount."),
    ("warranty", "Warranty certificate or terms", 20, {DocType.warranty_certificate}, "Upload the warranty card/certificate or the warranty terms from the seller or manufacturer."),
    ("payment", "Proof of payment", 15, {DocType.payment_proof}, "Upload a bank/UPI/card statement entry or payment receipt showing the amount paid."),
    ("defect", "Defect evidence (photos, video, service report)", 20, {DocType.defect_evidence}, "Add clear photos/video of the defect or a service-centre diagnostic report, with dates."),
    ("complaint", "Your complaint or communication with the seller", 10, {DocType.complaint_record, DocType.chat_screenshot}, "Add your written complaint, email or chat screenshots showing when you reported the problem."),
    ("seller_response", "Seller's response", 10, {DocType.seller_response}, "Upload the seller's reply. If they have not replied, a dated follow-up from you helps show you tried to resolve it."),
]

FORMULA = (
    "Completeness score = sum of weights of evidence categories found: "
    + ", ".join(f"{label.split(' (')[0]} {w}" for _, label, w, _, _ in _REQUIRED)
    + " (total 100). A category counts as found when at least one uploaded document or document section is classified into it."
)
DISCLAIMER = "This score measures how complete your documentation is. It is NOT a probability of winning a dispute or legal case."


def analyze_gaps(docs: list[Document]) -> GapReport:
    sections_by_doc = {d.id: detect_evidence_sections(d) for d in docs}
    items: list[GapItem] = []
    score = 0
    for key, label, weight, types, suggestion in _REQUIRED:
        matching_ids: list[str] = []
        page_refs: list[GapPageRef] = []
        for d in docs:
            matched_sections = [s for s in sections_by_doc[d.id] if s["doc_type"] in types]
            if matched_sections:
                matching_ids.append(d.id)
                for s in matched_sections:
                    page_refs.append(
                        GapPageRef(
                            document_id=d.id,
                            filename=d.filename,
                            page=int(s["page"]),
                            quote=str(s.get("quote", "")),
                        )
                    )
            elif d.doc_type in types:
                matching_ids.append(d.id)
                page_refs.append(GapPageRef(document_id=d.id, filename=d.filename, page=1, quote=""))

        found = bool(matching_ids)
        if found:
            score += weight
        items.append(
            GapItem(
                key=key,
                label=label,
                weight=weight,
                status="found" if found else "missing",
                document_ids=matching_ids,
                page_refs=page_refs,
                suggestion="" if found else suggestion,
            )
        )
    return GapReport(items=items, score=score, formula=FORMULA, disclaimer=DISCLAIMER)


def gap_findings(case_id: str, gaps: GapReport) -> list[Finding]:
    """Missing-evidence items as findings (no source facts: absence is not quotable)."""
    out = []
    for it in gaps.items:
        if it.status == "missing":
            out.append(Finding(
                id=new_id("find"), case_id=case_id, type="missing_evidence", severity="medium" if it.weight >= 15 else "low",
                title=f"Missing: {it.label}", explanation=it.suggestion,
            ))
    return out
