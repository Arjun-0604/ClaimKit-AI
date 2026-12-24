"""Pydantic models shared by services and the API."""
from __future__ import annotations

from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from enum import Enum
from typing import Literal, Optional
from uuid import uuid4

from pydantic import BaseModel, Field, field_validator, model_validator


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid4().hex[:10]}"


def utcnow_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class DocType(str, Enum):
    invoice = "invoice"
    warranty_certificate = "warranty_certificate"
    payment_proof = "payment_proof"
    seller_response = "seller_response"
    complaint_record = "complaint_record"
    defect_evidence = "defect_evidence"
    chat_screenshot = "chat_screenshot"
    product_listing = "product_listing"
    other = "other"


# Where a statement comes from. Drives how much trust the engine gives a fact.
AssertedBy = Literal["record", "seller", "user"]

# Verification vocabulary (see docs/ARCHITECTURE.md):
#   verified      - grounded in a record document (invoice/warranty/payment) and not contradicted
#   seller_claim  - a statement made by the seller; an assertion, not proof
#   user_claim    - provided by the consumer; not independently verified
#   unverified    - grounded but needs human review (low confidence / OCR / unclear source)
#   contradicted  - participates in a detected contradiction
#   user_corrected- manually corrected by the user
FactStatus = Literal["verified", "seller_claim", "user_claim", "unverified", "contradicted", "user_corrected"]

FACT_FIELDS = (
    "invoice_number",
    "order_id",
    "product_name",
    "seller_name",
    "purchase_date",
    "purchase_amount",
    "warranty_duration_months",
    "warranty_expiry_date",
    "payment_method",
    "payment_reference",
    "payment_date",
    "defect_reported_date",
    "complaint_date",
    "seller_response_date",
    "important_statement",
)
DATE_FIELDS = {"purchase_date", "warranty_expiry_date", "payment_date", "defect_reported_date", "complaint_date", "seller_response_date"}


class Fact(BaseModel):
    """One row of the evidence ledger. Every fact keeps its source reference."""

    id: str = Field(default_factory=lambda: new_id("fact"))
    case_id: str
    document_id: str
    field: str
    value: str  # value as it appears in the document
    normalized_value: Optional[str] = None  # ISO date, decimal amount, or integer months
    supporting_text: str
    page: int = 1
    char_start: Optional[int] = None  # offsets into the page text, for highlighting
    char_end: Optional[int] = None
    confidence: float = 0.9
    status: FactStatus = "unverified"
    asserted_by: AssertedBy = "record"
    extraction_method: Literal["rule", "gemini", "manual"] = "rule"
    created_at: str = Field(default_factory=utcnow_iso)

    @field_validator("field")
    @classmethod
    def _known_field(cls, v: str) -> str:
        if v not in FACT_FIELDS:
            raise ValueError(f"unknown fact field: {v}")
        return v

    @field_validator("confidence")
    @classmethod
    def _conf_range(cls, v: float) -> float:
        if not 0.0 <= v <= 1.0:
            raise ValueError("confidence must be between 0 and 1")
        return v

    @model_validator(mode="after")
    def _validate_normalized(self) -> "Fact":
        nv = self.normalized_value
        if nv is None:
            return self
        if self.field in DATE_FIELDS:
            d = date.fromisoformat(nv)  # raises ValueError if malformed
            if not (2000 <= d.year <= 2100):
                raise ValueError(f"date out of plausible range: {nv}")
        elif self.field == "purchase_amount":
            try:
                amt = Decimal(nv)
            except InvalidOperation as exc:
                raise ValueError(f"bad amount: {nv}") from exc
            if amt <= 0:
                raise ValueError("amount must be positive")
        elif self.field == "warranty_duration_months":
            months = int(nv)
            if not 1 <= months <= 120:
                raise ValueError("warranty duration out of range")
        return self


class Document(BaseModel):
    id: str = Field(default_factory=lambda: new_id("doc"))
    case_id: str
    user_id: str
    filename: str
    stored_path: str
    mime_type: str
    size_bytes: int
    sha256: str
    doc_type: DocType = DocType.other
    classification_confidence: float = 0.0
    status: Literal["uploaded", "processing", "processed", "needs_text", "failed"] = "uploaded"
    status_detail: str = ""
    page_count: int = 0
    pages: list[str] = Field(default_factory=list)  # extracted text per page (index 0 = page 1)
    text_source: Literal["pdf_text", "ocr", "manual", "none"] = "none"
    uploaded_at: str = Field(default_factory=utcnow_iso)


class Case(BaseModel):
    id: str = Field(default_factory=lambda: new_id("case"))
    user_id: str
    title: str
    product_name: str = ""
    seller_name: str = ""
    description: str = ""
    status: Literal["open", "analyzed", "report_ready"] = "open"
    created_at: str = Field(default_factory=utcnow_iso)
    updated_at: str = Field(default_factory=utcnow_iso)
    last_analyzed_at: Optional[str] = None


class EvidenceRef(BaseModel):
    fact_id: str
    document_id: str
    document_name: str
    page: int
    text: str
    field: str
    value: str


class Finding(BaseModel):
    id: str = Field(default_factory=lambda: new_id("find"))
    case_id: str
    type: str
    severity: Literal["high", "medium", "low", "info"]
    title: str
    explanation: str
    fact_ids: list[str] = Field(default_factory=list)
    evidence: list[EvidenceRef] = Field(default_factory=list)
    # "rule_verified": produced by a deterministic Python rule over cited facts.
    verification_status: Literal["rule_verified", "needs_review"] = "rule_verified"


class TimelineEvent(BaseModel):
    id: str = Field(default_factory=lambda: new_id("evt"))
    case_id: str
    date: Optional[str] = None  # ISO date, None when unknown
    date_certain: bool = True
    kind: str
    title: str
    detail: str = ""
    party: Literal["record", "seller", "user", "system"] = "record"
    disputed: bool = False
    evidence: list[EvidenceRef] = Field(default_factory=list)


class GapPageRef(BaseModel):
    document_id: str
    filename: str
    page: int
    quote: str = ""


class GapItem(BaseModel):
    key: str
    label: str
    weight: int
    status: Literal["found", "missing"]
    document_ids: list[str] = Field(default_factory=list)
    page_refs: list[GapPageRef] = Field(default_factory=list)
    suggestion: str = ""


class GapReport(BaseModel):
    items: list[GapItem]
    score: int
    formula: str
    disclaimer: str


class CaseCreate(BaseModel):
    title: str = Field(min_length=3, max_length=120)
    product_name: str = Field(default="", max_length=120)
    seller_name: str = Field(default="", max_length=120)
    description: str = Field(default="", max_length=2000)


class FactCorrection(BaseModel):
    value: str = Field(min_length=1, max_length=500)


class DocumentTextUpdate(BaseModel):
    """Manual transcription for scans when no OCR/AI is available."""

    pages: list[str] = Field(min_length=1, max_length=50)
    doc_type: Optional[DocType] = None
