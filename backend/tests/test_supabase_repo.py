"""Comprehensive tests for SupabaseRepository and DB_PROVIDER selection (mocked PostgREST HTTP)."""
from __future__ import annotations

import uuid
from typing import Any

import httpx
import pytest

from app.db import store
from app.db.supabase_repo import SupabaseRepository, to_uuid
from app.models.schemas import Case, DocType, Document, EvidenceRef, Fact, Finding, TimelineEvent
from app.services.gaps import analyze_gaps


class _FakePostgREST:
    """In-memory PostgREST simulator enforcing table schemas, filters, and FK cascades."""

    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {
            "cases": [],
            "documents": [],
            "extracted_facts": [],
            "findings": [],
            "events": [],
            "evidence_links": [],
        }
        self.fail_next: int | None = None

    def _check_error(self, url: str) -> httpx.Response | None:
        if self.fail_next is not None:
            code = self.fail_next
            self.fail_next = None
            return httpx.Response(code, request=httpx.Request("GET", url), json={"message": "simulated error"})
        return None

    @staticmethod
    def _table(url: str) -> str:
        return url.rstrip("/").split("/rest/v1/")[-1].split("?")[0]

    @staticmethod
    def _match(row: dict[str, Any], params: dict[str, str] | None) -> bool:
        if not params:
            return True
        for k, v in params.items():
            if k in {"order", "limit", "select"}:
                continue
            if v.startswith("eq."):
                if str(row.get(k)) != v[3:]:
                    return False
        return True

    def get(self, url: str, headers=None, params=None, timeout=None) -> httpx.Response:
        err = self._check_error(url)
        if err:
            return err
        tbl = self._table(url)
        rows = [dict(r) for r in self.tables[tbl] if self._match(r, params)]
        if params and "limit" in params:
            rows = rows[: int(params["limit"])]
        return httpx.Response(200, request=httpx.Request("GET", url), json=rows)

    def post(self, url: str, headers=None, json=None, timeout=None) -> httpx.Response:
        err = self._check_error(url)
        if err:
            return err
        tbl = self._table(url)
        items = json if isinstance(json, list) else [json]
        inserted = []
        for item in items:
            row = dict(item)
            row.setdefault("id", str(uuid.uuid4()))
            self.tables[tbl].append(row)
            inserted.append(dict(row))
        return httpx.Response(201, request=httpx.Request("POST", url), json=inserted)

    def patch(self, url: str, headers=None, params=None, json=None, timeout=None) -> httpx.Response:
        err = self._check_error(url)
        if err:
            return err
        tbl = self._table(url)
        updated = []
        for r in self.tables[tbl]:
            if self._match(r, params):
                r.update(json or {})
                updated.append(dict(r))
        return httpx.Response(200, request=httpx.Request("PATCH", url), json=updated)

    def delete(self, url: str, headers=None, params=None, timeout=None) -> httpx.Response:
        err = self._check_error(url)
        if err:
            return err
        tbl = self._table(url)
        deleted_ids = {r["id"] for r in self.tables[tbl] if self._match(r, params)}
        self.tables[tbl] = [r for r in self.tables[tbl] if not self._match(r, params)]
        # Simulate ON DELETE CASCADE for cases and documents
        if tbl == "cases" and deleted_ids:
            for child in ("documents", "extracted_facts", "findings", "events", "evidence_links"):
                self.tables[child] = [r for r in self.tables[child] if r.get("case_id") not in deleted_ids]
        elif tbl == "documents" and deleted_ids:
            self.tables["extracted_facts"] = [r for r in self.tables["extracted_facts"] if r.get("document_id") not in deleted_ids]
        return httpx.Response(204, request=httpx.Request("DELETE", url))


@pytest.fixture
def fake_pg(monkeypatch):
    pg = _FakePostgREST()
    monkeypatch.setattr(httpx, "get", pg.get)
    monkeypatch.setattr(httpx, "post", pg.post)
    monkeypatch.setattr(httpx, "patch", pg.patch)
    monkeypatch.setattr(httpx, "delete", pg.delete)
    return pg


def test_to_uuid_deterministic_and_preserves_existing_uuid():
    raw_uuid = "11111111-2222-3333-4444-555555555555"
    assert to_uuid(raw_uuid) == raw_uuid
    u1 = to_uuid("case_abc123")
    u2 = to_uuid("case_abc123")
    assert u1 == u2
    assert uuid.UUID(u1).version == 5


def test_get_repo_provider_selection_and_validation(monkeypatch):
    from dataclasses import replace
    from app.db import supabase_repo

    orig = store.settings
    store._repo = None
    monkeypatch.setattr(store, "settings", replace(orig, db_provider="json"))
    assert isinstance(store.get_repo(), store.JsonRepository)

    store._repo = None
    bad_cfg = replace(orig, db_provider="supabase", supabase_url="", supabase_service_key="")
    monkeypatch.setattr(store, "settings", bad_cfg)
    monkeypatch.setattr(supabase_repo, "settings", bad_cfg)
    with pytest.raises(ValueError, match="SUPABASE_URL"):
        store.get_repo()

    good_cfg = replace(orig, db_provider="supabase", supabase_url="https://example.supabase.co", supabase_service_key="sb_secret_test")
    monkeypatch.setattr(store, "settings", good_cfg)
    monkeypatch.setattr(supabase_repo, "settings", good_cfg)
    repo = store.get_repo()
    assert isinstance(repo, SupabaseRepository)
    store._repo = None


def test_supabase_repo_full_crud_mapping_and_restart_persistence(fake_pg):
    repo1 = SupabaseRepository(url="https://example.supabase.co", service_key="sb_secret_test")
    case = repo1.create_case(Case(id="case_demo1", user_id="user_a", title="NovaBook X14"))
    assert case.id == to_uuid("case_demo1")
    assert repo1.get_case("case_demo1", "user_a") is not None
    assert repo1.get_case("case_demo1", "user_b") is None  # user isolation
    assert len(repo1.list_cases("user_a")) == 1

    doc = repo1.add_document(
        Document(
            id="doc_1",
            case_id=case.id,
            user_id="user_a",
            filename="warranty.pdf",
            stored_path="user_a/case_demo1/doc_1_warranty.pdf",
            mime_type="application/pdf",
            size_bytes=1234,
            sha256="a" * 64,
            doc_type=DocType.warranty_certificate,
            status="processed",
            pages=["Warranty valid until 9 May 2027"],
            page_count=1,
            text_source="pdf_text",
        )
    )
    assert doc.stored_path == "user_a/case_demo1/doc_1_warranty.pdf"
    assert fake_pg.tables["documents"][0]["storage_path"] == doc.stored_path

    doc.doc_type = DocType.invoice
    updated_doc = repo1.update_document(doc)
    assert updated_doc.doc_type == DocType.invoice

    fact = Fact(
        id="fact_1",
        case_id=case.id,
        document_id=doc.id,
        field="warranty_expiry_date",
        value="9 May 2027",
        normalized_value="2027-05-09",
        supporting_text="Warranty valid until 9 May 2027",
        page=1,
        char_start=0,
        char_end=31,
        status="verified",
    )
    repo1.replace_facts(case.id, [fact])
    assert len(repo1.list_facts(case.id)) == 1
    assert repo1.get_fact("fact_1") is not None

    fact.value = "10 May 2027"
    fact.status = "user_corrected"
    repo1.update_fact(fact)
    assert repo1.get_fact("fact_1").value == "10 May 2027"

    ref = EvidenceRef(
        fact_id=fact.id,
        document_id=doc.id,
        document_name=doc.filename,
        page=1,
        text=fact.supporting_text,
        field=fact.field,
        value=fact.value,
    )
    finding = Finding(
        id="find_1",
        case_id=case.id,
        type="seller_statement_contradicts_record",
        severity="high",
        title="Warranty conflict",
        explanation="Dates disagree.",
        fact_ids=[fact.id],
        evidence=[ref],
    )
    event = TimelineEvent(
        id="evt_1",
        case_id=case.id,
        date="2027-05-09",
        kind="warranty_expiry",
        title="Warranty expires",
        party="record",
        disputed=True,
        evidence=[ref],
    )
    gaps = analyze_gaps([doc])
    repo1.save_analysis(case.id, [finding], [event], gaps)
    case.status = "analyzed"
    repo1.update_case(case)

    # Simulate backend restart with a brand-new SupabaseRepository instance.
    repo2 = SupabaseRepository(url="https://example.supabase.co", service_key="sb_secret_test")
    loaded_findings = repo2.list_findings(case.id)
    assert len(loaded_findings) == 1
    assert loaded_findings[0].evidence[0].document_name == "warranty.pdf"
    assert loaded_findings[0].evidence[0].fact_id == to_uuid("fact_1")

    loaded_events = repo2.list_events(case.id)
    assert len(loaded_events) == 1
    assert loaded_events[0].date == "2027-05-09"
    assert loaded_events[0].evidence[0].text == "Warranty valid until 9 May 2027"

    loaded_gaps = repo2.get_gaps(case.id)
    assert loaded_gaps is not None and loaded_gaps.score == gaps.score

    # Delete document clears stale analysis; delete case cascades cleanly.
    assert repo2.delete_document(doc.id, "user_b") is None
    assert repo2.delete_document(doc.id, "user_a") is not None
    assert repo2.list_findings(case.id) == []
    assert repo2.delete_case(case.id, "user_a") == []
    assert repo2.get_case(case.id, "user_a") is None


def test_supabase_repo_propagates_http_errors_without_fallback(fake_pg):
    repo = SupabaseRepository(url="https://example.supabase.co", service_key="sb_secret_test")
    fake_pg.fail_next = 503
    with pytest.raises(httpx.HTTPStatusError):
        repo.list_cases("user_a")
