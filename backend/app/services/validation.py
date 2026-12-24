"""Pydantic validation + grounding checks. Nothing enters the evidence ledger without passing through here."""
from __future__ import annotations

import re
from typing import Optional

from pydantic import ValidationError

from app.models.schemas import DATE_FIELDS, Fact
from app.services.dateparse import parse_amount, parse_date


def _squash(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip().lower()


def locate(page_text: str, supporting_text: str) -> Optional[tuple[int, int]]:
    """Find supporting_text inside page_text ignoring whitespace differences. Returns (start, end) or None."""
    tokens = supporting_text.split()
    if not tokens:
        return None
    pattern = r"\s+".join(re.escape(t) for t in tokens)
    m = re.search(pattern, page_text, re.I)
    return (m.start(), m.end()) if m else None


def is_grounded(pages: list[str], page: int, supporting_text: str) -> bool:
    """True only if the quoted evidence literally appears on the stated page (whitespace/case-insensitive)."""
    if page < 1 or page > len(pages):
        return False
    return locate(pages[page - 1], supporting_text) is not None


def normalize_value(field: str, value: str) -> Optional[str]:
    """Return the canonical form of a value (ISO date / decimal amount / months) or None if not parseable."""
    if field in DATE_FIELDS:
        d = parse_date(value)
        return d.isoformat() if d else None
    if field == "purchase_amount":
        a = parse_amount(value)
        return f"{a:.2f}" if a is not None else None
    if field == "warranty_duration_months":
        m = re.search(r"(\d{1,3})\s*(year|yr|month)", value, re.I)
        if m:
            n = int(m.group(1))
            return str(n * 12 if m.group(2).lower() in {"year", "yr"} else n)
        if value.strip().isdigit():
            return value.strip()
        return None
    return None


TYPED_FIELDS = DATE_FIELDS | {"purchase_amount", "warranty_duration_months"}

_REF_CODE_ONLY = re.compile(r"^(?:[A-Z]{2,10}-)*RESP-\d+$|^(?:[A-Z]{2,10}-)*CMP-\d+$|^DEMO-(?:CMP|SELLER-RESP|ORD)-\S+$", re.I)


def is_plausible_value(field: str, value: str) -> bool:
    """Semantic quality check so truncated fragments or mis-matched IDs are never marked verified."""
    v = value.strip()
    if not v:
        return False
    if field == "payment_reference":
        # Must look like a real reference (at least 6 chars, contains at least one digit, not a word fragment).
        return len(v) >= 6 and any(ch.isdigit() for ch in v) and " " not in v
    if field == "payment_method":
        # Concise method (e.g. UPI, Credit Card, NEFT, Net Banking), never a multi-sentence paragraph.
        return 2 <= len(v) <= 45 and len(v.split()) <= 5 and "\n" not in v
    if field == "seller_name":
        if len(v) < 2 or len(v) > 100 or "\n" in v:
            return False
        if _REF_CODE_ONLY.match(v) or re.match(r"^(?:RESP|CMP|ORD|INV)-\d+$", v, re.I):
            return False
        return any(ch.isalpha() for ch in v)
    if field == "product_name":
        return 2 <= len(v) <= 120 and "\n" not in v and any(ch.isalpha() for ch in v)
    if field in {"invoice_number", "order_id"}:
        return len(v) >= 4 and any(ch.isdigit() for ch in v) and " " not in v
    return True


def build_fact(pages: list[str], **kwargs) -> tuple[Optional[Fact], Optional[str]]:
    """Validate and ground a candidate fact. Returns (fact, None) or (None, reason_for_rejection)."""
    field = kwargs["field"]
    value = str(kwargs["value"]).strip()
    support = str(kwargs["supporting_text"]).strip()
    page = int(kwargs.get("page", 1))
    if not value or not support:
        return None, f"{field}: empty value or supporting text"
    if not is_grounded(pages, page, support):
        return None, f"{field}: supporting text not found on page {page} (rejected as ungrounded)"
    if kwargs.get("normalized_value") is None and field in TYPED_FIELDS:
        norm = normalize_value(field, value)
        if norm is None:
            return None, f"{field}: could not parse '{value}'"
        kwargs["normalized_value"] = norm
    span = locate(pages[page - 1], support)
    try:
        fact = Fact(
            value=value,
            supporting_text=support[:400],
            page=page,
            char_start=span[0] if span else None,
            char_end=span[1] if span else None,
            **{k: v for k, v in kwargs.items() if k not in {"value", "supporting_text", "page"}},
        )
    except (ValidationError, ValueError) as exc:
        return None, f"{field}: failed validation ({exc.errors()[0]['msg'] if isinstance(exc, ValidationError) else exc})"
    return fact, None
