"""Optional personal-information redaction for exported reports (regex based - best effort, review before sharing)."""
from __future__ import annotations

import re

_PATTERNS: list[tuple[re.Pattern, str]] = [
    (re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"), "[EMAIL REDACTED]"),
    (re.compile(r"\b\d{4}[\s-]?\d{4}[\s-]?\d{4}[\s-]?\d{4}\b"), "[CARD REDACTED]"),
    (re.compile(r"\b\d{4}\s\d{4}\s\d{4}\b"), "[ID REDACTED]"),  # Aadhaar-style 12 digits
    (re.compile(r"(?:\+91[\s-]?|0)?\b[6-9]\d{4}[\s-]?\d{5}\b"), "[PHONE REDACTED]"),
    (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "[PAN REDACTED]"),
]


def redact(text: str) -> str:
    for pat, repl in _PATTERNS:
        text = pat.sub(repl, text)
    return text


def mask_reference(value: str) -> str:
    """Keep only the last 4 characters of a transaction/reference number."""
    return value if len(value) <= 4 else "*" * (len(value) - 4) + value[-4:]
