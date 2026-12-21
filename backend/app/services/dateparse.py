"""Date and amount parsing helpers (Indian conventions: dd/mm/yyyy, ₹ / Rs. / INR)."""
from __future__ import annotations

import calendar
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation

_MONTHS = {m.lower(): i for i, m in enumerate(calendar.month_name) if m}
_MONTHS.update({m.lower(): i for i, m in enumerate(calendar.month_abbr) if m})
_MONTHS["sept"] = 9

_MONTH_RE = "|".join(sorted(_MONTHS, key=len, reverse=True))

# 10 May 2026 | 10th May, 2026
_DMY_TEXT = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?[\s\-]+({_MONTH_RE})\.?,?[\s\-]+(\d{{4}})\b", re.I)
# May 10, 2026 | May 10th 2026
_MDY_TEXT = re.compile(rf"\b({_MONTH_RE})\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?\s+(\d{{4}})\b", re.I)
# 2026-05-10
_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
# 10/05/2026 | 10-05-2026 | 10.05.2026  (interpreted as dd/mm/yyyy)
_NUMERIC = re.compile(r"\b(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{4})\b")


@dataclass(frozen=True)
class DateMatch:
    value: date
    start: int
    end: int
    raw: str
    ambiguous: bool = False  # dd/mm vs mm/dd cannot be told apart (both <= 12)


def _safe(y: int, m: int, d: int) -> date | None:
    try:
        return date(y, m, d)
    except ValueError:
        return None


def find_dates(text: str) -> list[DateMatch]:
    found: list[DateMatch] = []
    taken: list[tuple[int, int]] = []

    def free(s: int, e: int) -> bool:
        return all(e <= a or s >= b for a, b in taken)

    def add(m: re.Match, d: date | None, ambiguous: bool = False) -> None:
        if d and free(m.start(), m.end()):
            taken.append((m.start(), m.end()))
            found.append(DateMatch(d, m.start(), m.end(), m.group(0), ambiguous))

    for m in _ISO.finditer(text):
        add(m, _safe(int(m.group(1)), int(m.group(2)), int(m.group(3))))
    for m in _DMY_TEXT.finditer(text):
        add(m, _safe(int(m.group(3)), _MONTHS[m.group(2).lower()], int(m.group(1))))
    for m in _MDY_TEXT.finditer(text):
        add(m, _safe(int(m.group(3)), _MONTHS[m.group(1).lower()], int(m.group(2))))
    for m in _NUMERIC.finditer(text):
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        add(m, _safe(y, b, a), ambiguous=(a <= 12 and b <= 12 and a != b))
    return sorted(found, key=lambda d: d.start)


def parse_date(text: str) -> date | None:
    matches = find_dates(text)
    return matches[0].value if matches else None


_AMOUNT = re.compile(r"(?:₹|Rs\.?|INR)\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)", re.I)
_BARE_NUMBER = re.compile(r"^\s*([0-9][0-9,]*(?:\.[0-9]{1,2})?)\s*$")


@dataclass(frozen=True)
class AmountMatch:
    value: Decimal
    start: int
    end: int
    raw: str


def find_amounts(text: str) -> list[AmountMatch]:
    out = []
    for m in _AMOUNT.finditer(text):
        try:
            out.append(AmountMatch(Decimal(m.group(1).replace(",", "")), m.start(), m.end(), m.group(0)))
        except InvalidOperation:
            continue
    return out


def parse_amount(text: str) -> Decimal | None:
    am = find_amounts(text)
    if am:
        return am[0].value
    m = _BARE_NUMBER.match(text)
    if m:
        try:
            return Decimal(m.group(1).replace(",", ""))
        except InvalidOperation:
            return None
    return None


def add_months(d: date, months: int) -> date:
    y = d.year + (d.month - 1 + months) // 12
    m = (d.month - 1 + months) % 12 + 1
    day = min(d.day, calendar.monthrange(y, m)[1])
    return date(y, m, day)


def expected_warranty_end(purchase: date, months: int) -> date:
    """A warranty of N months starting on the purchase date customarily ends the day before the N-month anniversary."""
    from datetime import timedelta

    return add_months(purchase, months) - timedelta(days=1)


def fmt_date(iso: str | None) -> str:
    if not iso:
        return "Unknown date"
    d = date.fromisoformat(iso)
    return f"{d.day} {calendar.month_name[d.month]} {d.year}"


def fmt_amount(dec_str: str | None) -> str:
    if not dec_str:
        return ""
    d = Decimal(dec_str)
    whole, _, frac = f"{d:.2f}".partition(".")
    # Indian digit grouping: last 3 digits, then groups of 2
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        whole = ",".join(parts + [tail])
    return f"₹{whole}" + (f".{frac}" if frac != "00" else "")
