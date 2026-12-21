"""Case timeline reconstruction. Every event cites its source; uncertain/unknown dates are marked."""
from __future__ import annotations

from app.models.schemas import Document, Fact, TimelineEvent
from app.services.dateparse import fmt_amount, fmt_date
from app.services.ledger import evidence_ref

_EVENT_FIELDS = {
    # field: (kind, title for record/user, title for seller assertion)
    "purchase_date": ("purchase", "Product purchased", "Seller states purchase date"),
    "payment_date": ("payment", "Payment completed", "Seller states payment date"),
    "warranty_expiry_date": ("warranty_expiry", "Warranty expires (per records)", "Seller claims warranty expired"),
    "defect_reported_date": ("defect", "Defect reported", "Defect noted by seller"),
    "complaint_date": ("complaint", "Complaint submitted", "Seller acknowledges complaint"),
    "seller_response_date": ("seller_response", "Seller responded", "Seller responded"),
}


def build_timeline(case_id: str, facts: list[Fact], docs: dict[str, Document], contradicted_values: set[str] | None = None) -> list[TimelineEvent]:
    events: list[TimelineEvent] = []
    amounts = {f.document_id: f for f in facts if f.field == "purchase_amount" and f.normalized_value}
    for f in facts:
        spec = _EVENT_FIELDS.get(f.field)
        if not spec or not f.normalized_value:
            continue
        kind, title, seller_title = spec
        is_seller = f.asserted_by == "seller"
        detail = f"Source: {docs[f.document_id].filename}, page {f.page}." if f.document_id in docs else ""
        if f.field == "purchase_date" and f.document_id in amounts:
            detail = f"Amount {fmt_amount(amounts[f.document_id].normalized_value)}. " + detail
        events.append(TimelineEvent(
            case_id=case_id,
            date=f.normalized_value,
            date_certain=f.confidence >= 0.8 and f.status != "unverified",
            kind=kind,
            title=seller_title if (is_seller and f.field != "seller_response_date") else title,
            detail=detail,
            party=f.asserted_by,
            disputed=f.status == "contradicted",
            evidence=[evidence_ref(f, docs)],
        ))
    # Merge identical (kind, date, party) events backed by several documents.
    merged: dict[tuple[str, str, str], TimelineEvent] = {}
    for e in events:
        key = (e.kind, e.date or "", e.party)
        if key in merged:
            merged[key].evidence.extend(e.evidence)
            merged[key].disputed = merged[key].disputed or e.disputed
            merged[key].date_certain = merged[key].date_certain and e.date_certain
        else:
            merged[key] = e
    ordered = sorted(merged.values(), key=lambda e: (e.date or "9999-12-31", e.kind))
    return ordered


def describe_event_date(e: TimelineEvent) -> str:
    base = fmt_date(e.date)
    return base if e.date_certain else f"{base} (uncertain - needs review)"
