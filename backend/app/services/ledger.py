"""Evidence ledger helpers: who asserted a fact and how far it can be trusted."""
from __future__ import annotations

from app.models.schemas import AssertedBy, DocType, Document, EvidenceRef, Fact

_RECORD_TYPES = {DocType.invoice, DocType.warranty_certificate, DocType.payment_proof, DocType.product_listing}


def asserted_by_for(doc_type: DocType) -> AssertedBy:
    if doc_type in _RECORD_TYPES:
        return "record"
    if doc_type == DocType.seller_response:
        return "seller"
    return "user"


def assign_status(fact: Fact, doc: Document) -> None:
    """Initial verification status. Later stages may escalate to 'contradicted'.

    - record documents with high-confidence, text-layer extraction -> verified
    - seller statements -> seller_claim (an assertion, never proof)
    - consumer-provided material -> user_claim
    - OCR output, chats, unknown documents, or low confidence -> unverified (needs review)
    """
    if fact.status in {"user_corrected", "contradicted"}:
        return
    if fact.asserted_by == "seller":
        fact.status = "seller_claim"
    elif fact.asserted_by == "record" and fact.confidence >= 0.8 and doc.text_source in {"pdf_text", "manual"}:
        fact.status = "verified"
    elif doc.doc_type in {DocType.complaint_record, DocType.defect_evidence}:
        fact.status = "user_claim"
    else:
        fact.status = "unverified"


def evidence_ref(fact: Fact, docs: dict[str, Document]) -> EvidenceRef:
    d = docs.get(fact.document_id)
    return EvidenceRef(
        fact_id=fact.id,
        document_id=fact.document_id,
        document_name=d.filename if d else "(deleted document)",
        page=fact.page,
        text=fact.supporting_text,
        field=fact.field,
        value=fact.value,
    )
