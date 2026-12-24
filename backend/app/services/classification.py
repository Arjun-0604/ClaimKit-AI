"""Document & page-level classification. Transparent keyword scoring (explainable to judges, no black box)."""
from __future__ import annotations

import re

from app.models.schemas import DocType, Document

# (pattern, weight) per type. Filename hints count for whole-document classification.
_RULES: dict[DocType, list[tuple[str, int]]] = {
    DocType.invoice: [
        (r"\btax invoice\b", 5), (r"\binvoice\b", 3), (r"\bgstin?\b", 3), (r"\bbill (?:no|number)\b", 3),
        (r"\binvoice (?:no|number|date)\b", 4), (r"\bfinal\s+(?:invoice\s+)?amount\b", 3), (r"\bgrand total\b", 2),
        (r"\bhsn\b", 2), (r"\bsold by\b", 1), (r"\border\s+id\b", 2),
    ],
    DocType.warranty_certificate: [
        (r"\bwarranty (?:certificate|card)\b", 6), (r"\bwarranty (?:valid|period|expir)", 3), (r"\bwarranty terms\b", 3),
        (r"\bserial (?:no|number)\b", 2), (r"\bcovered under warranty\b", 2),
    ],
    DocType.payment_proof: [
        (r"\bpayment (?:receipt|confirmation|successful)\b", 5), (r"\bbank\s+statement\b", 4),
        (r"\btransaction (?:id|ref)\b", 2), (r"\butr\b", 3),
        (r"\bupi\b", 2), (r"\bpaid (?:via|using|by)\b", 2), (r"\bpayment (?:method|mode)\b", 2),
    ],
    DocType.seller_response: [
        (r"\bseller\s+response\b", 6), (r"\bresponse\s+(?:date|reference)\b", 4),
        (r"\bseller\s+statement\b", 5), (r"\bdear (?:customer|sir|madam|mr|ms|mrs)\b", 2),
        (r"\bregarding your (?:complaint|request|ticket|claim)\b", 4),
        (r"\bwe (?:regret|are unable|cannot|can not|have reviewed|are reviewing)\b", 3),
        (r"\bcustomer (?:care|support|service)\b", 2),
        (r"\b(?:rejected|declined|not covered|out of warranty|not yet been approved)\b", 3),
        (r"\bregards\b", 1), (r"\bsubject:", 2),
    ],
    DocType.complaint_record: [
        (r"\bcustomer\s+complaint\b", 6), (r"\bcomplaint\s+(?:id|number|date|no|reference|category)\b", 5),
        (r"\bcustomer\s+statement\b", 4), (r"\bi (?:am writing|wish to complain|would like to report)\b", 4),
        (r"\bi contacted the seller\b", 3), (r"\bgrievance\b", 3),
        (r"\bticket (?:id|number)\b", 2), (r"\bdefect(?:ive)? reported\b", 2),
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

# Lines describing missing/absent proof must never trigger false-positive category matches.
_ABSENCE_LINE = re.compile(r"^\s*(?:[-*•]\s*)?(?:no|without|missing|absent)\s+", re.I)


def _strip_absence_lines(text: str) -> str:
    return "\n".join(line for line in text.splitlines() if not _ABSENCE_LINE.match(line))


def classify_document(filename: str, text: str) -> tuple[DocType, float]:
    """Return (type, confidence 0-1). Falls back to DocType.other when nothing scores."""
    cleaned = _strip_absence_lines(text)
    scores: dict[DocType, int] = {}
    for dtype, rules in _RULES.items():
        s = sum(w for pat, w in rules if re.search(pat, cleaned, re.I))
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


def classify_page(page_text: str) -> tuple[DocType, float, str]:
    """Classify a single page without filename bias. Returns (doc_type, confidence, supporting_quote)."""
    cleaned = _strip_absence_lines(page_text)
    if not cleaned.strip():
        return DocType.other, 0.0, ""
    # Meta/limitations/declaration pages must not be classified as seller responses or primary evidence.
    if re.search(r"\b(?:important\s+evidence\s+limitations|testing\s+scope\s+declaration|intentional\s+gaps)\b", cleaned, re.I):
        return DocType.other, 0.0, ""

    scores: dict[DocType, int] = {}
    matched_quotes: dict[DocType, str] = {}
    for dtype, rules in _RULES.items():
        s = 0
        best_line = ""
        best_w = 0
        for pat, w in rules:
            m = re.search(pat, cleaned, re.I)
            if m:
                s += w
                if w > best_w:
                    best_w = w
                    # Grab the full line containing the match as supporting quote.
                    for line in cleaned.splitlines():
                        if re.search(pat, line, re.I):
                            best_line = line.strip()[:200]
                            break
        if s:
            scores[dtype] = s
            matched_quotes[dtype] = best_line

    if not scores:
        return DocType.other, 0.0, ""

    # An invoice page that also mentions Payment Method / Transaction Reference is still an invoice,
    # NOT independent proof of payment (unless it has no invoice score).
    if scores.get(DocType.invoice, 0) >= 5 and DocType.payment_proof in scores:
        scores.pop(DocType.payment_proof, None)

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best, best_score = ranked[0]
    if best_score < 4:
        return DocType.other, 0.2, ""
    runner_up = ranked[1][1] if len(ranked) > 1 else 0
    confidence = min(0.98, 0.5 + 0.06 * best_score - 0.04 * runner_up)
    return best, round(max(confidence, 0.35), 2), matched_quotes.get(best, "")


def classify_pages(pages: list[str], fallback_type: DocType = DocType.other) -> list[tuple[DocType, float, str]]:
    """Return per-page (doc_type, confidence, supporting_quote) for every page in a document."""
    out: list[tuple[DocType, float, str]] = []
    for text in pages:
        dtype, conf, quote = classify_page(text)
        if dtype == DocType.other and fallback_type != DocType.other:
            out.append((fallback_type, 0.5, ""))
        else:
            out.append((dtype, conf, quote))
    return out


def detect_evidence_sections(doc: Document) -> list[dict]:
    """Identify distinct evidence categories across pages of a single document."""
    if not doc.pages:
        return [{"doc_type": doc.doc_type, "page": 1, "quote": "", "confidence": doc.classification_confidence}]

    sections: list[dict] = []
    seen_types: set[DocType] = set()
    for page_no, text in enumerate(doc.pages, start=1):
        dtype, conf, quote = classify_page(text)
        if dtype != DocType.other and dtype not in seen_types:
            seen_types.add(dtype)
            sections.append({"doc_type": dtype, "page": page_no, "quote": quote, "confidence": conf})

    # Always include the primary document classification if no section matched it.
    if doc.doc_type != DocType.other and doc.doc_type not in seen_types:
        sections.insert(0, {"doc_type": doc.doc_type, "page": 1, "quote": "", "confidence": doc.classification_confidence})
    return sections
