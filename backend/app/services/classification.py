"""Document classification. Transparent keyword scoring (explainable to judges, no black box)."""
from __future__ import annotations

import re

from app.models.schemas import DocType

# (pattern, weight) per type. Filename hints count too.
_RULES: dict[DocType, list[tuple[str, int]]] = {
    DocType.invoice: [
        (r"\btax invoice\b", 5), (r"\binvoice\b", 3), (r"\bgstin?\b", 3), (r"\bbill (?:no|number)\b", 3),
        (r"\binvoice (?:no|number|date)\b", 3), (r"\bgrand total\b", 2), (r"\bhsn\b", 2), (r"\bsold by\b", 1),
    ],
    DocType.warranty_certificate: [
        (r"\bwarranty (?:certificate|card)\b", 6), (r"\bwarranty (?:valid|period|expir)", 3), (r"\bwarranty terms\b", 3),
        (r"\bserial (?:no|number)\b", 2), (r"\bcovered under warranty\b", 2),
    ],
    DocType.payment_proof: [
        (r"\bpayment (?:receipt|confirmation|successful)\b", 5), (r"\btransaction (?:id|ref)", 3), (r"\butr\b", 3),
        (r"\bupi\b", 2), (r"\bpaid (?:via|using|by)\b", 2), (r"\bpayment (?:method|mode)\b", 2),
    ],
    DocType.seller_response: [
        (r"\bdear (?:customer|sir|madam|mr|ms|mrs)\b", 2), (r"\bregarding your (?:complaint|request|ticket|claim)\b", 4),
        (r"\bwe (?:regret|are unable|cannot|can not|have reviewed)\b", 3), (r"\bcustomer (?:care|support|service)\b", 2),
        (r"\b(?:rejected|declined|not covered|out of warranty)\b", 3), (r"\bregards\b", 1), (r"\bsubject:", 2),
    ],
    DocType.complaint_record: [
        (r"\bcomplaint (?:id|number|date|no)\b", 5), (r"\bi (?:am writing|wish to complain|would like to report)\b", 4),
        (r"\bgrievance\b", 3), (r"\bticket (?:id|number)\b", 2), (r"\bdefect(?:ive)? reported\b", 2),
    ],
    DocType.defect_evidence: [
        (r"\bdefect (?:photo|photograph|image|report)\b", 5), (r"\bdiagnostic report\b", 4), (r"\bservice report\b", 3),
        (r"\bjob ?sheet\b", 3), (r"\btechnician\b", 2),
    ],
    DocType.chat_screenshot: [
        (r"\bwhatsapp\b", 5), (r"\bchat\b", 2), (r"\btyping\b", 1), (r"\b(?:read|delivered)\b", 1),
    ],
    DocType.product_listing: [
        (r"\badd to cart\b", 4), (r"\bproduct (?:details|description|listing)\b", 3), (r"\bin stock\b", 2),
    ],
}

_FILENAME_HINTS = {
    DocType.invoice: ["invoice", "bill"],
    DocType.warranty_certificate: ["warranty"],
    DocType.payment_proof: ["payment", "receipt", "upi", "transaction"],
    DocType.seller_response: ["response", "reply", "seller"],
    DocType.complaint_record: ["complaint", "grievance"],
    DocType.defect_evidence: ["defect", "damage", "photo"],
    DocType.chat_screenshot: ["whatsapp", "chat"],
}


def classify_document(filename: str, text: str) -> tuple[DocType, float]:
    """Return (type, confidence 0-1). Falls back to DocType.other when nothing scores."""
    scores: dict[DocType, int] = {}
    for dtype, rules in _RULES.items():
        s = sum(w for pat, w in rules if re.search(pat, text, re.I))
        name = filename.lower()
        s += 3 * sum(1 for hint in _FILENAME_HINTS.get(dtype, []) if hint in name)
        if s:
            scores[dtype] = s
    if not scores:
        return DocType.other, 0.0
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best, best_score = ranked[0]
    runner_up = ranked[1][1] if len(ranked) > 1 else 0
    if best_score < 3:
        return DocType.other, 0.2
    confidence = min(0.98, 0.5 + 0.06 * best_score - 0.04 * runner_up)
    return best, round(max(confidence, 0.3), 2)
