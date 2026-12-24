"""Database access service.

`Repository` is the interface the rest of the app depends on. `JsonRepository` is a zero-setup local
implementation (a JSON file) so the project runs immediately. `database/schema.sql` contains the Supabase
(PostgreSQL + Row Level Security) schema that mirrors these collections; implementing a `SupabaseRepository`
against the same interface is the planned production step (see docs/ROADMAP.md).
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Protocol, TypeVar

from pydantic import BaseModel

from app.core.config import settings
from app.models.schemas import Case, Document, Fact, Finding, GapReport, TimelineEvent, utcnow_iso

T = TypeVar("T", bound=BaseModel)


class Repository(Protocol):
    def create_case(self, case: Case) -> Case: ...
    def get_case(self, case_id: str, user_id: str) -> Case | None: ...
    def list_cases(self, user_id: str) -> list[Case]: ...
    def update_case(self, case: Case) -> Case: ...
    def delete_case(self, case_id: str, user_id: str) -> list[Document]: ...
    def add_document(self, doc: Document) -> Document: ...
    def get_document(self, doc_id: str, user_id: str) -> Document | None: ...
    def list_documents(self, case_id: str) -> list[Document]: ...
    def update_document(self, doc: Document) -> Document: ...
    def delete_document(self, doc_id: str, user_id: str) -> Document | None: ...
    def replace_facts(self, case_id: str, facts: list[Fact]) -> None: ...
    def list_facts(self, case_id: str) -> list[Fact]: ...
    def get_fact(self, fact_id: str) -> Fact | None: ...
    def update_fact(self, fact: Fact) -> Fact: ...
    def save_analysis(self, case_id: str, findings: list[Finding], events: list[TimelineEvent], gaps: GapReport) -> None: ...
    def list_findings(self, case_id: str) -> list[Finding]: ...
    def list_events(self, case_id: str) -> list[TimelineEvent]: ...
    def get_gaps(self, case_id: str) -> GapReport | None: ...


class JsonRepository:
    def __init__(self, path: Path | None = None) -> None:
        self._path = path or settings.store_path
        self._lock = threading.RLock()
        self._data: dict = {"cases": {}, "documents": {}, "facts": {}, "findings": {}, "events": {}, "gaps": {}}
        self._load()

    # ---- persistence -------------------------------------------------
    def _load(self) -> None:
        if self._path.exists():
            try:
                self._data.update(json.loads(self._path.read_text(encoding="utf-8")))
            except json.JSONDecodeError:
                # Keep a copy of the unreadable file instead of silently discarding it.
                self._path.rename(self._path.with_suffix(".corrupt.json"))

    def _flush(self) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".tmp")
        tmp.write_text(json.dumps(self._data, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self._path)

    # ---- cases ---------------------------------------------------------
    def create_case(self, case: Case) -> Case:
        with self._lock:
            self._data["cases"][case.id] = case.model_dump()
            self._flush()
        return case

    def get_case(self, case_id: str, user_id: str) -> Case | None:
        row = self._data["cases"].get(case_id)
        if not row or row["user_id"] != user_id:  # user-specific access control
            return None
        return Case(**row)

    def list_cases(self, user_id: str) -> list[Case]:
        rows = [Case(**r) for r in self._data["cases"].values() if r["user_id"] == user_id]
        return sorted(rows, key=lambda c: c.created_at, reverse=True)

    def update_case(self, case: Case) -> Case:
        with self._lock:
            case.updated_at = utcnow_iso()
            self._data["cases"][case.id] = case.model_dump()
            self._flush()
        return case

    def delete_case(self, case_id: str, user_id: str) -> list[Document]:
        """Delete a case and everything under it. Returns its documents so files can be removed."""
        with self._lock:
            case = self.get_case(case_id, user_id)
            if not case:
                return []
            docs = self.list_documents(case_id)
            for d in docs:
                self._data["documents"].pop(d.id, None)
            for key in ("facts", "findings", "events", "gaps"):
                self._data[key].pop(case_id, None)
            self._data["cases"].pop(case_id, None)
            self._flush()
            return docs

    # ---- documents -------------------------------------------------------
    def add_document(self, doc: Document) -> Document:
        with self._lock:
            self._data["documents"][doc.id] = doc.model_dump()
            self._flush()
        return doc

    def get_document(self, doc_id: str, user_id: str) -> Document | None:
        row = self._data["documents"].get(doc_id)
        if not row or row["user_id"] != user_id:
            return None
        return Document(**row)

    def list_documents(self, case_id: str) -> list[Document]:
        rows = [Document(**r) for r in self._data["documents"].values() if r["case_id"] == case_id]
        return sorted(rows, key=lambda d: d.uploaded_at)

    def update_document(self, doc: Document) -> Document:
        with self._lock:
            self._data["documents"][doc.id] = doc.model_dump()
            self._flush()
        return doc

    def delete_document(self, doc_id: str, user_id: str) -> Document | None:
        with self._lock:
            doc = self.get_document(doc_id, user_id)
            if not doc:
                return None
            self._data["documents"].pop(doc_id, None)
            facts = self._data["facts"].get(doc.case_id, [])
            self._data["facts"][doc.case_id] = [f for f in facts if f["document_id"] != doc_id]
            # Analysis results depend on the document set; clear them so stale findings are never shown.
            for key in ("findings", "events", "gaps"):
                self._data[key].pop(doc.case_id, None)
            self._flush()
            return doc

    # ---- facts ---------------------------------------------------------------
    def replace_facts(self, case_id: str, facts: list[Fact]) -> None:
        with self._lock:
            self._data["facts"][case_id] = [f.model_dump() for f in facts]
            self._flush()

    def list_facts(self, case_id: str) -> list[Fact]:
        return [Fact(**r) for r in self._data["facts"].get(case_id, [])]

    def get_fact(self, fact_id: str) -> Fact | None:
        for rows in self._data["facts"].values():
            for r in rows:
                if r["id"] == fact_id:
                    return Fact(**r)
        return None

    def update_fact(self, fact: Fact) -> Fact:
        with self._lock:
            rows = self._data["facts"].get(fact.case_id, [])
            self._data["facts"][fact.case_id] = [fact.model_dump() if r["id"] == fact.id else r for r in rows]
            self._flush()
        return fact

    # ---- analysis results ------------------------------------------------------
    def save_analysis(self, case_id: str, findings: list[Finding], events: list[TimelineEvent], gaps: GapReport) -> None:
        with self._lock:
            self._data["findings"][case_id] = [f.model_dump() for f in findings]
            self._data["events"][case_id] = [e.model_dump() for e in events]
            self._data["gaps"][case_id] = gaps.model_dump()
            self._flush()

    def list_findings(self, case_id: str) -> list[Finding]:
        return [Finding(**r) for r in self._data["findings"].get(case_id, [])]

    def list_events(self, case_id: str) -> list[TimelineEvent]:
        return [TimelineEvent(**r) for r in self._data["events"].get(case_id, [])]

    def get_gaps(self, case_id: str) -> GapReport | None:
        row = self._data["gaps"].get(case_id)
        return GapReport(**row) if row else None


_repo: Repository | None = None


def get_repo() -> Repository:
    global _repo
    if _repo is None:
        if settings.db_provider == "supabase":
            from app.db.supabase_repo import SupabaseRepository

            _repo = SupabaseRepository()
        else:
            _repo = JsonRepository()
    return _repo


def set_repo(repo: Repository) -> None:
    """Swap the repository (used by tests and by a future Supabase implementation)."""
    global _repo
    _repo = repo
