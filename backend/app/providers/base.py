"""Provider interfaces. Swap implementations (sponsor APIs, other LLMs, Supabase Storage) without touching services."""
from __future__ import annotations

from typing import Protocol


class OCRProvider(Protocol):
    name: str

    def available(self) -> bool: ...

    def image_to_text(self, image_bytes: bytes) -> str:
        """Return recognised text for one image. Return "" if nothing could be read."""


class AIProvider(Protocol):
    name: str

    def available(self) -> bool: ...

    def extract_facts(self, doc_type: str, page_texts: list[str]) -> list[dict]:
        """Return candidate facts as dicts: {field, value, supporting_text, page, confidence}.

        Callers MUST treat the output as untrusted: every supporting_text is checked against the real
        document text before a fact is accepted (see services/extraction.py)."""

    def classify(self, filename: str, text: str) -> str | None:
        """Optionally return a document type string, or None to defer to rule-based classification."""

    def describe_image(self, image_bytes: bytes, mime_type: str) -> str:
        """Optional vision fallback: transcribe an image. Return "" if unsupported."""

    def summarize_case(self, case_title: str, facts: list[dict], findings: list[dict], events: list[dict], gaps: dict) -> dict | None:
        """Return a grounded English-only summary dict citing only supplied fact IDs, or None when unavailable."""


class StorageProvider(Protocol):
    name: str

    def save(self, user_id: str, case_id: str, doc_id: str, filename: str, data: bytes) -> str:
        """Persist bytes and return an opaque storage key."""

    def load(self, key: str) -> bytes: ...

    def delete(self, key: str) -> None: ...
