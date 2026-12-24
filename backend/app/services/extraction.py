"""Structured extraction: deterministic rules first, optional LLM second (always grounded + validated).

Principle: never invent missing information. A field is emitted only when the document text contains it,
and every fact stores the exact supporting sentence, page and character span.
"""
from __future__ import annotations

import re
from typing import Iterator

from app.models.schemas import DocType, Document, Fact
from app.providers.base import AIProvider
from app.services.classification import classify_pages
from app.services.dateparse import find_amounts, find_dates
from app.services.ledger import asserted_by_for, assign_status
from app.services.validation import build_fact, is_plausible_value, normalize_value

# ---- label patterns for dates ---------------------------------------------------------------------
_DATE_LABELS: list[tuple[str, re.Pattern]] = [
    ("purchase_date", re.compile(r"(?:date of purchase|purchase date|invoice date|date of invoice|order date|bought on|purchased on|date of sale)", re.I)),
    ("warranty_expiry_date", re.compile(r"(?:warranty\s+(?:valid\s+)?(?:until|till|upto|up to|expiry(?: date)?|expires?(?: on)?|ends?(?: on)?|end date|valid through)|valid\s+(?:until|till|upto|up to|through)|expiry date|expiration date)", re.I)),
    ("payment_date", re.compile(r"(?:payment date|paid on|transaction date|date of payment|payment made on)", re.I)),
    ("defect_reported_date", re.compile(r"(?:defect\s+(?:reported|noticed|first (?:observed|noticed))(?:\s+on|\s+date)?|date of defect|issue\s+(?:reported|first noticed)(?:\s+on)?|problem (?:started|reported)(?: on)?)", re.I)),
    ("complaint_date", re.compile(r"(?:complaint\s+(?:date|raised|registered|lodged|submitted)(?:\s+on)?|date of complaint|ticket\s+(?:raised|created)(?:\s+on)?)", re.I)),
    ("seller_response_date", re.compile(r"(?:response date|date of response|replied on)", re.I)),
]

# "Date:" generic label -> field depends on the document type
_GENERIC_DATE = re.compile(r"^\s*(?:date|dated|sent)\s*[:\-]\s*", re.I)
_GENERIC_DATE_FIELD = {
    DocType.invoice: "purchase_date",
    DocType.payment_proof: "payment_date",
    DocType.seller_response: "seller_response_date",
    DocType.complaint_record: "complaint_date",
}

_WARRANTY_TRIGGER = re.compile(r"warrant\w*", re.I)
_EXPIRY_VERB = re.compile(r"\b(expired|expires?|expiry|expiring|ended|ends|lapsed|valid\s+(?:until|till|upto|up to|through)|until|till)\b", re.I)
_COMPLAINT_REF = re.compile(r"(?:complaint|ticket|request|claim)\s+(?:dated|raised on|registered on|submitted on|lodged on|of)\s+", re.I)

_DURATION = [
    re.compile(r"(\d{1,2})\s*(year|yr|month)s?\b[^.\n]{0,25}?warrant\w*", re.I),
    re.compile(r"warrant\w*[^.\n]{0,30}?(\d{1,2})\s*(year|yr|month)s?\b", re.I),
]

_PRODUCT = re.compile(r"(?:^(?:product\s+name|item\s+description|device\s+name)\s+|(?:\b(?:product(?:\s+name)?|item(?:\s+description)?|device(?:\s+name)?)\s*[:\-]\s*))(?P<v>[^\n]+)", re.I)
_MODEL = re.compile(r"\bmodel(?:\s+name|\s+no|\s+number)?\s*[:\-]\s*(?P<v>[^\n]+)", re.I)
_SELLER = re.compile(r"(?:^(?:sold\s+by|seller\s+name|vendor\s+name|merchant\s+name|store\s+name|dealer\s+name)\s+|(?:^|\s)(?:sold\s+by|seller(?:\s+name)?|vendor(?:\s+name)?|merchant(?:\s+name)?|store(?:\s+name)?|dealer(?:\s+name)?)\s*[:\-]\s*)(?P<v>[^\n]+)", re.I)
_PAY_METHOD = re.compile(r"\b(?:payment\s+(?:method|mode)|mode\s+of\s+payment|paid\s+(?:via|using|by))(?:\s*[:\-]\s*|\s+)(?P<v>[^\n]+)", re.I)
_PAY_REF = re.compile(r"\b(?:transaction\s+(?:id|ref(?:erence)?(?:\s+(?:no|number))?)|utr(?:\s+(?:no|number))?|txn\s+id|payment\s+ref(?:erence)?(?:\s+(?:no|number))?|reference\s+(?:id|no|number))(?:\s*[:\-#]\s*|\s+)(?P<v>[A-Za-z0-9][A-Za-z0-9\-_/]{4,})", re.I)
_INVOICE_NO = re.compile(r"\b(?:invoice\s+(?:no|number|#)|bill\s+(?:no|number|#))(?:\s*[:\-#]\s*|\s+)(?P<v>[A-Za-z0-9][A-Za-z0-9\-_/]{3,})", re.I)
_ORDER_ID = re.compile(r"\b(?:order\s+(?:id|no|number|#))(?:\s*[:\-#]\s*|\s+)(?P<v>[A-Za-z0-9][A-Za-z0-9\-_/]{3,})", re.I)

# Known field labels so a value captured on one line never swallows the next column/label.
_NEXT_LABEL_STOP = re.compile(
    r"\s+(?:transaction\s+(?:id|ref|reference)|payment\s+(?:status|method|mode|date)|order\s+id|invoice\s+(?:no|number|date)|model\s*[:\-]|quantity\s*[:\-]|unit\s+price|discount\s*[:\-]|tax\s*[:\-]|final\s+(?:invoice\s+)?amount)",
    re.I,
)

# amount label priority: lower number wins. Subtotals/tax/discount lines are excluded per-line.
_AMOUNT_LABELS: list[tuple[int, re.Pattern]] = [
    (1, re.compile(r"\b(?:final\s+invoice\s+amount|final\s+amount|grand\s+total|total\s+amount(?:\s+paid|\s+payable)?|amount\s+paid|total\s+paid|net\s+(?:amount|payable))\b", re.I)),
    (2, re.compile(r"\b(?:invoice\s+(?:total|value|amount)|amount|total)\b(?!\s*(?:tax|gst))", re.I)),
]
_LINE_TAX_DISCOUNT = re.compile(r"^\s*(?:sub\s*-?\s*total|tax|gst|cgst|sgst|igst|discount)\b", re.I)
_BARE_AMOUNT = re.compile(r"\b([0-9][0-9,]*(?:\.[0-9]{1,2})?)\b")

_STATEMENT_KEYWORDS = re.compile(r"warrant|refund|replace|reject|declin|not covered|expired|unable|cannot|can't|repair|void|goodwill|out of|delivered|reviewing|not yet been approved", re.I)
_STATEMENT_DOCTYPES = {DocType.seller_response, DocType.complaint_record, DocType.chat_screenshot, DocType.other}


def _clean_value(v: str, max_len: int = 120) -> str:
    v = _NEXT_LABEL_STOP.split(v.strip())[0]
    v = re.split(r"\s{3,}|\s\|\s|\t", v.strip())[0]
    v = re.sub(r"\s*\((?:fictional|synthetic|test|sample)[^)]*\)\s*$", "", v, flags=re.I)
    return v.strip(" .;,")[:max_len]


def _clean_payment_method(v: str) -> str:
    v = _clean_value(v, 60)
    # Strip trailing notes like "(fictional transaction)".
    v = re.sub(r"\s*\([^)]*\)\s*$", "", v).strip(" .;,")
    return v[:45]


def _sentences(page_text: str) -> Iterator[str]:
    for para in re.split(r"\n\s*\n", page_text):
        joined = re.sub(r"\s+", " ", para).strip()
        for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z\"'(])", joined):
            s = sent.strip()
            if s:
                yield s


_TABLE_LABEL = re.compile(
    r"^(?:seller(?:\s+name)?|sold\s+by|vendor(?:\s+name)?|merchant(?:\s+name)?|product(?:\s+name)?|model(?:\s+identifier|\s+name|\s+no|\s+number)?|invoice\s+(?:no|number|date)|order\s+(?:id|no|number)|purchase\s+date|payment\s+(?:method|mode|date)|transaction\s+(?:id|ref(?:erence)?(?:\s+(?:no|number))?)|utr(?:\s+(?:no|number))?|final\s+(?:invoice\s+)?amount|grand\s+total|total\s+amount|amount\s+paid|complaint\s+date|response\s+date)\s*:?$",
    re.I,
)
_ABSENCE_STATEMENT = re.compile(r"^\s*(?:\d+[\.\)]\s*|[-*•]\s*)?(?:no|without|missing|absent)\s+", re.I)


def _segments(page_text: str) -> Iterator[str]:
    """Yield each line, adjacent label+value table pairs (with or without colons), and sentences."""
    seen: set[str] = set()
    lines = [line.strip() for line in page_text.splitlines() if line.strip()]
    for s in lines:
        if s not in seen:
            seen.add(s)
            yield s
    for i in range(len(lines) - 1):
        lbl, val = lines[i], lines[i + 1]
        if lbl.endswith(":") and not val.endswith(":") and len(val) <= 120:
            pair = f"{lbl} {val}"
            if pair not in seen:
                seen.add(pair)
                yield pair
        elif _TABLE_LABEL.match(lbl) and not _TABLE_LABEL.match(val) and len(val) <= 120:
            pair = f"{lbl} {val}"
            if pair not in seen:
                seen.add(pair)
                yield pair
    for para in re.split(r"\n\s*\n", page_text):
        joined = re.sub(r"\s+", " ", para).strip()
        for sent in re.split(r"(?<=[.!?])\s+(?=[A-Z\"'(])", joined):
            s = sent.strip()
            if len(s) > 12 and s not in seen:
                seen.add(s)
                yield s


def _candidates_for_page(doc_type: DocType, page_text: str) -> list[dict]:
    """Run all rules on one page. Returns raw candidates (not yet validated)."""
    out: list[dict] = []
    best_amount: tuple[int, dict] | None = None
    statements = 0

    for seg in _segments(page_text):
        # ---- labelled dates
        for field, label in _DATE_LABELS:
            m = label.search(seg)
            if m:
                dates = find_dates(seg[m.end():])
                if dates:
                    d = dates[0]
                    out.append({"field": field, "value": d.raw, "supporting_text": seg, "confidence": 0.6 if d.ambiguous else 0.95})
        g = _GENERIC_DATE.match(seg)
        if g and doc_type in _GENERIC_DATE_FIELD:
            dates = find_dates(seg[g.end():])
            if dates:
                d = dates[0]
                out.append({"field": _GENERIC_DATE_FIELD[doc_type], "value": d.raw, "supporting_text": seg, "confidence": 0.6 if d.ambiguous else 0.92})
        # ---- reference to the customer's complaint inside a seller reply
        cm = _COMPLAINT_REF.search(seg)
        if cm:
            dates = find_dates(seg[cm.end(): cm.end() + 40])
            if dates:
                out.append({"field": "complaint_date", "value": dates[0].raw, "supporting_text": seg, "confidence": 0.85})
        # ---- sentence-style warranty expiry claims ("warranty expired on 31 October 2026")
        for t in _WARRANTY_TRIGGER.finditer(seg):
            window = seg[t.end(): t.end() + 160]
            vm = _EXPIRY_VERB.search(window)
            if vm:
                dates = find_dates(window[vm.end(): vm.end() + 45])
                if dates:
                    out.append({"field": "warranty_expiry_date", "value": dates[0].raw, "supporting_text": seg, "confidence": 0.85})
                    break
        # ---- duration
        for pat in _DURATION:
            dm = pat.search(seg)
            if dm:
                out.append({"field": "warranty_duration_months", "value": dm.group(0), "supporting_text": seg, "confidence": 0.9})
                break
        # ---- text fields
        if doc_type in {DocType.invoice, DocType.warranty_certificate, DocType.payment_proof, DocType.product_listing, DocType.complaint_record, DocType.other}:
            invm = _INVOICE_NO.search(seg)
            if invm:
                val = invm.group("v").strip(" .;,")
                if is_plausible_value("invoice_number", val):
                    out.append({"field": "invoice_number", "value": val, "supporting_text": seg, "confidence": 0.92})
            ordm = _ORDER_ID.search(seg)
            if ordm:
                val = ordm.group("v").strip(" .;,")
                if is_plausible_value("order_id", val):
                    out.append({"field": "order_id", "value": val, "supporting_text": seg, "confidence": 0.92})
            pm = _PRODUCT.search(seg)
            if pm and not re.match(r"(?i)\s*(?:warranty|payment|gst|tax)", pm.group("v")):
                out.append({"field": "product_name", "value": _clean_value(pm.group("v")), "supporting_text": seg, "confidence": 0.92})
            elif not pm:
                mm = _MODEL.search(seg)
                if mm and not re.match(r"(?i)\s*(?:warranty|payment|gst|tax)", mm.group("v")):
                    out.append({"field": "product_name", "value": _clean_value(mm.group("v")), "supporting_text": seg, "confidence": 0.78})
        sm = _SELLER.search(seg)
        if sm:
            val = _clean_value(sm.group("v"))
            if is_plausible_value("seller_name", val):
                out.append({"field": "seller_name", "value": val, "supporting_text": seg, "confidence": 0.9})
        pmm = _PAY_METHOD.search(seg)
        if pmm:
            val = _clean_payment_method(pmm.group("v"))
            if is_plausible_value("payment_method", val):
                out.append({"field": "payment_method", "value": val, "supporting_text": seg, "confidence": 0.9})
        prm = _PAY_REF.search(seg)
        if prm:
            val = prm.group("v").strip(" .;,")
            if is_plausible_value("payment_reference", val):
                out.append({"field": "payment_reference", "value": val, "supporting_text": seg, "confidence": 0.92})
        # ---- purchase amount (one per page: best label priority wins)
        if doc_type in {DocType.invoice, DocType.payment_proof, DocType.product_listing, DocType.other}:
            for prio, label in _AMOUNT_LABELS:
                lm = label.search(seg)
                if not lm or _LINE_TAX_DISCOUNT.match(seg):
                    continue
                tail = seg[lm.end():]
                amounts = find_amounts(tail)
                if amounts:
                    raw = amounts[0].raw
                else:
                    bm = _BARE_AMOUNT.search(tail)
                    raw = bm.group(1) if bm and len(bm.group(1).replace(",", "")) >= 3 else None
                if raw and (best_amount is None or prio < best_amount[0]):
                    best_amount = (prio, {"field": "purchase_amount", "value": raw, "supporting_text": seg, "confidence": 0.95 if prio == 1 else 0.8})
                break

    if best_amount:
        out.append(best_amount[1])
    # Fallback header-line seller detection on invoice pages when no explicit "Seller:" label exists.
    if doc_type == DocType.invoice and not any(c["field"] == "seller_name" for c in out):
        for line in [ln.strip() for ln in page_text.splitlines() if ln.strip()][:6]:
            if re.search(r"\b(?:store|electronics|technologies|private limited|pvt\.?\s*ltd|retail|corp|inc|traders|mart|enterprises)\b", line, re.I) and not re.search(r"\b(?:invoice|receipt|order|claimkit|sample)\b", line, re.I):
                if is_plausible_value("seller_name", line):
                    out.append({"field": "seller_name", "value": line[:100], "supporting_text": line, "confidence": 0.82})
                    break
    # ---- notable statements (whole sentences only, skipping absence/limitation bullets)
    if doc_type in _STATEMENT_DOCTYPES:
        for sent in _sentences(page_text):
            if statements >= 6:
                break
            if _ABSENCE_STATEMENT.match(sent):
                continue
            if _STATEMENT_KEYWORDS.search(sent) and 30 < len(sent) <= 400 and not re.search(r"\b(?:From|Subject|Date|To)\s*:", sent):
                out.append({"field": "important_statement", "value": sent, "supporting_text": sent, "confidence": 0.7})
                statements += 1
    return out


def extract_facts(doc: Document, ai: AIProvider) -> tuple[list[Fact], list[str]]:
    """Extract facts from one processed document. Returns (facts, warnings)."""
    warnings: list[str] = []
    page_types = classify_pages(doc.pages, fallback_type=doc.doc_type)
    facts: list[Fact] = []
    seen: dict[tuple[str, str | None, str], int] = {}

    def accept(cand: dict, page: int, method: str, page_dtype: DocType) -> None:
        page_asserted_by = asserted_by_for(page_dtype)
        fact, reason = build_fact(
            doc.pages,
            case_id=doc.case_id,
            document_id=doc.id,
            field=cand["field"],
            value=cand["value"],
            supporting_text=cand["supporting_text"],
            page=page,
            confidence=float(cand.get("confidence", 0.8)),
            asserted_by=page_asserted_by,
            extraction_method=method,
        )
        if not fact:
            warnings.append(f"{doc.filename}: {reason}")
            return
        if doc.text_source == "ocr":
            fact.confidence = round(min(fact.confidence, 0.85) * 0.9, 2)
        assign_status(fact, doc, effective_doc_type=page_dtype)
        key = (fact.field, fact.normalized_value, fact.value if fact.field in {"important_statement"} else "")
        if key in seen:
            idx = seen[key]
            if fact.confidence > facts[idx].confidence:
                facts[idx] = fact
            return
        seen[key] = len(facts)
        facts.append(fact)

    for page_no, text in enumerate(doc.pages, start=1):
        page_dtype = page_types[page_no - 1][0] if page_no - 1 < len(page_types) else doc.doc_type
        for cand in _candidates_for_page(page_dtype, text):
            accept(cand, page_no, "rule", page_dtype)

    # Optional LLM pass: can only ADD grounded facts for fields the rules did not find.
    if ai.available():
        rule_fields = {(f.field) for f in facts if f.field != "important_statement"}
        for item in ai.extract_facts(doc.doc_type.value, doc.pages):
            field = str(item.get("field", ""))
            if field in rule_fields and field != "important_statement":
                continue
            try:
                page = int(item.get("page", 1))
            except (TypeError, ValueError):
                page = 1
            page_dtype = page_types[page - 1][0] if 1 <= page <= len(page_types) else doc.doc_type
            accept(
                {
                    "field": field,
                    "value": item.get("value", ""),
                    "supporting_text": item.get("supporting_text", ""),
                    "confidence": min(float(item.get("confidence", 0.7) or 0.7), 0.85),
                },
                page,
                "gemini",
                page_dtype,
            )
    return facts, warnings


__all__ = ["extract_facts", "normalize_value"]
