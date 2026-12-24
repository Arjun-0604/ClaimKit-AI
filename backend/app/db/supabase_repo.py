"""Supabase PostgreSQL repository via PostgREST (`/rest/v1/*`) using httpx.

Maps between ClaimKit's Pydantic models (`Case`, `Document`, `Fact`, `Finding`, `TimelineEvent`, `GapReport`)
and `database/schema.sql` using the server-side `SUPABASE_SERVICE_KEY`.
"""
from __future__ import annotations

import uuid
from typing import Any

import httpx

from app.core.config import settings
from app.models.schemas import Case, Document, EvidenceRef, Fact, Finding, GapReport, TimelineEvent, utcnow_iso
from app.services.gaps import analyze_gaps

_UUID_NAMESPACE = uuid.NAMESPACE_URL


def to_uuid(raw_id: str) -> str:
    """Return a canonical UUID string for any application ID or existing UUID."""
    try:
        return str(uuid.UUID(str(raw_id)))
    except (ValueError, AttributeError, TypeError):
        return str(uuid.uuid5(_UUID_NAMESPACE, f"claimkit:{raw_id}"))


class SupabaseRepository:
    """Persistent PostgreSQL repository backed by Supabase PostgREST."""

    name = "supabase"

    def __init__(self, url: str | None = None, service_key: str | None = None, timeout: float = 30.0) -> None:
        self.url = (url or settings.supabase_url).rstrip("/")
        self.service_key = service_key or settings.supabase_service_key
        if not self.url or not self.service_key:
            raise ValueError("SUPABASE_URL and SUPABASE_SERVICE_KEY are required when DB_PROVIDER=supabase")
        self.timeout = timeout

    def _headers(self, prefer: str | None = None) -> dict[str, str]:
        h = {
            "Authorization": f"Bearer {self.service_key}",
            "apikey": self.service_key,
            "Content-Type": "application/json",
        }
        if prefer:
            h["Prefer"] = prefer
        return h

    def _rest(self, table: str) -> str:
        return f"{self.url}/rest/v1/{table}"

    def _get(self, table: str, params: dict[str, str]) -> list[dict[str, Any]]:
        resp = httpx.get(self._rest(table), headers=self._headers(), params=params, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, list) else []

    def _post(self, table: str, payload: dict[str, Any] | list[dict[str, Any]], *, prefer: str = "return=representation") -> list[dict[str, Any]]:
        resp = httpx.post(self._rest(table), headers=self._headers(prefer), json=payload, timeout=self.timeout)
        resp.raise_for_status()
        if not resp.content:
            return []
        data = resp.json()
        return data if isinstance(data, list) else [data]

    def _patch(self, table: str, params: dict[str, str], payload: dict[str, Any]) -> list[dict[str, Any]]:
        resp = httpx.patch(self._rest(table), headers=self._headers("return=representation"), params=params, json=payload, timeout=self.timeout)
        resp.raise_for_status()
        if not resp.content:
            return []
        data = resp.json()
        return data if isinstance(data, list) else [data]

    def _delete(self, table: str, params: dict[str, str]) -> None:
        resp = httpx.delete(self._rest(table), headers=self._headers(), params=params, timeout=self.timeout)
        resp.raise_for_status()

    # ---- row mappers ---------------------------------------------------------
    @staticmethod
    def _case_from_row(r: dict[str, Any]) -> Case:
        return Case(
            id=str(r["id"]),
            user_id=str(r["user_id"]),
            title=r["title"],
            product_name=r.get("product_name", ""),
            seller_name=r.get("seller_name", ""),
            description=r.get("description", ""),
            status=r.get("status", "open"),
            created_at=str(r.get("created_at") or utcnow_iso()),
            updated_at=str(r.get("updated_at") or utcnow_iso()),
            last_analyzed_at=r.get("last_analyzed_at"),
        )

    @staticmethod
    def _doc_from_row(r: dict[str, Any]) -> Document:
        return Document(
            id=str(r["id"]),
            case_id=str(r["case_id"]),
            user_id=str(r["user_id"]),
            filename=r["filename"],
            stored_path=r.get("storage_path", ""),
            mime_type=r["mime_type"],
            size_bytes=int(r["size_bytes"]),
            sha256=r["sha256"],
            doc_type=r.get("doc_type", "other"),
            classification_confidence=float(r.get("classification_confidence", 0.0)),
            status=r.get("status", "uploaded"),
            status_detail=r.get("status_detail", ""),
            page_count=int(r.get("page_count", 0)),
            pages=list(r.get("pages") or []),
            text_source=r.get("text_source", "none"),
            uploaded_at=str(r.get("uploaded_at") or utcnow_iso()),
        )

    @staticmethod
    def _fact_from_row(r: dict[str, Any]) -> Fact:
        return Fact(
            id=str(r["id"]),
            case_id=str(r["case_id"]),
            document_id=str(r["document_id"]),
            field=r["field"],
            value=r["value"],
            normalized_value=r.get("normalized_value"),
            supporting_text=r["supporting_text"],
            page=int(r.get("page", 1)),
            char_start=r.get("char_start"),
            char_end=r.get("char_end"),
            confidence=float(r.get("confidence", 0.9)),
            status=r.get("status", "unverified"),
            asserted_by=r.get("asserted_by", "record"),
            extraction_method=r.get("extraction_method", "rule"),
            created_at=str(r.get("created_at") or utcnow_iso()),
        )

    # ---- cases ---------------------------------------------------------------
    def create_case(self, case: Case) -> Case:
        payload = {
            "id": to_uuid(case.id),
            "user_id": to_uuid(case.user_id),
            "title": case.title,
            "product_name": case.product_name,
            "seller_name": case.seller_name,
            "description": case.description,
            "status": case.status,
            "last_analyzed_at": case.last_analyzed_at,
            "created_at": case.created_at,
            "updated_at": case.updated_at,
        }
        rows = self._post("cases", payload)
        return self._case_from_row(rows[0]) if rows else case

    def get_case(self, case_id: str, user_id: str) -> Case | None:
        rows = self._get("cases", {"id": f"eq.{to_uuid(case_id)}", "user_id": f"eq.{to_uuid(user_id)}", "limit": "1"})
        return self._case_from_row(rows[0]) if rows else None

    def list_cases(self, user_id: str) -> list[Case]:
        rows = self._get("cases", {"user_id": f"eq.{to_uuid(user_id)}", "order": "created_at.desc"})
        return [self._case_from_row(r) for r in rows]

    def update_case(self, case: Case) -> Case:
        case.updated_at = utcnow_iso()
        payload = {
            "title": case.title,
            "product_name": case.product_name,
            "seller_name": case.seller_name,
            "description": case.description,
            "status": case.status,
            "last_analyzed_at": case.last_analyzed_at,
            "updated_at": case.updated_at,
        }
        rows = self._patch("cases", {"id": f"eq.{to_uuid(case.id)}", "user_id": f"eq.{to_uuid(case.user_id)}"}, payload)
        return self._case_from_row(rows[0]) if rows else case

    def delete_case(self, case_id: str, user_id: str) -> list[Document]:
        case = self.get_case(case_id, user_id)
        if not case:
            return []
        docs = self.list_documents(case.id)
        self._delete("cases", {"id": f"eq.{to_uuid(case.id)}", "user_id": f"eq.{to_uuid(user_id)}"})
        return docs

    # ---- documents -----------------------------------------------------------
    def add_document(self, doc: Document) -> Document:
        payload = {
            "id": to_uuid(doc.id),
            "case_id": to_uuid(doc.case_id),
            "user_id": to_uuid(doc.user_id),
            "filename": doc.filename,
            "storage_path": doc.stored_path,
            "mime_type": doc.mime_type,
            "size_bytes": doc.size_bytes,
            "sha256": doc.sha256,
            "doc_type": doc.doc_type.value if hasattr(doc.doc_type, "value") else str(doc.doc_type),
            "classification_confidence": doc.classification_confidence,
            "status": doc.status,
            "status_detail": doc.status_detail,
            "page_count": doc.page_count,
            "pages": doc.pages,
            "text_source": doc.text_source,
            "uploaded_at": doc.uploaded_at,
        }
        rows = self._post("documents", payload)
        return self._doc_from_row(rows[0]) if rows else doc

    def get_document(self, doc_id: str, user_id: str) -> Document | None:
        rows = self._get("documents", {"id": f"eq.{to_uuid(doc_id)}", "user_id": f"eq.{to_uuid(user_id)}", "limit": "1"})
        return self._doc_from_row(rows[0]) if rows else None

    def list_documents(self, case_id: str) -> list[Document]:
        rows = self._get("documents", {"case_id": f"eq.{to_uuid(case_id)}", "order": "uploaded_at.asc"})
        return [self._doc_from_row(r) for r in rows]

    def update_document(self, doc: Document) -> Document:
        payload = {
            "doc_type": doc.doc_type.value if hasattr(doc.doc_type, "value") else str(doc.doc_type),
            "classification_confidence": doc.classification_confidence,
            "status": doc.status,
            "status_detail": doc.status_detail,
            "page_count": doc.page_count,
            "pages": doc.pages,
            "text_source": doc.text_source,
        }
        rows = self._patch("documents", {"id": f"eq.{to_uuid(doc.id)}", "user_id": f"eq.{to_uuid(doc.user_id)}"}, payload)
        return self._doc_from_row(rows[0]) if rows else doc

    def delete_document(self, doc_id: str, user_id: str) -> Document | None:
        doc = self.get_document(doc_id, user_id)
        if not doc:
            return None
        self._delete("documents", {"id": f"eq.{to_uuid(doc.id)}", "user_id": f"eq.{to_uuid(user_id)}"})
        cid = to_uuid(doc.case_id)
        # Clear stale analysis results when a document is removed.
        self._delete("evidence_links", {"case_id": f"eq.{cid}"})
        self._delete("findings", {"case_id": f"eq.{cid}"})
        self._delete("events", {"case_id": f"eq.{cid}"})
        return doc

    # ---- facts ---------------------------------------------------------------
    def replace_facts(self, case_id: str, facts: list[Fact]) -> None:
        cid = to_uuid(case_id)
        self._delete("extracted_facts", {"case_id": f"eq.{cid}"})
        if not facts:
            return
        rows = [
            {
                "id": to_uuid(f.id),
                "case_id": cid,
                "document_id": to_uuid(f.document_id),
                "field": f.field,
                "value": f.value,
                "normalized_value": f.normalized_value,
                "supporting_text": f.supporting_text,
                "page": f.page,
                "char_start": f.char_start,
                "char_end": f.char_end,
                "confidence": f.confidence,
                "status": f.status,
                "asserted_by": f.asserted_by,
                "extraction_method": f.extraction_method,
                "created_at": f.created_at,
            }
            for f in facts
        ]
        self._post("extracted_facts", rows, prefer="return=minimal")

    def list_facts(self, case_id: str) -> list[Fact]:
        rows = self._get("extracted_facts", {"case_id": f"eq.{to_uuid(case_id)}", "order": "created_at.asc"})
        return [self._fact_from_row(r) for r in rows]

    def get_fact(self, fact_id: str) -> Fact | None:
        rows = self._get("extracted_facts", {"id": f"eq.{to_uuid(fact_id)}", "limit": "1"})
        return self._fact_from_row(rows[0]) if rows else None

    def update_fact(self, fact: Fact) -> Fact:
        payload = {
            "value": fact.value,
            "normalized_value": fact.normalized_value,
            "status": fact.status,
            "confidence": fact.confidence,
            "extraction_method": fact.extraction_method,
        }
        rows = self._patch("extracted_facts", {"id": f"eq.{to_uuid(fact.id)}"}, payload)
        return self._fact_from_row(rows[0]) if rows else fact

    # ---- analysis results ----------------------------------------------------
    def save_analysis(self, case_id: str, findings: list[Finding], events: list[TimelineEvent], gaps: GapReport) -> None:
        cid = to_uuid(case_id)
        self._delete("evidence_links", {"case_id": f"eq.{cid}"})
        self._delete("findings", {"case_id": f"eq.{cid}"})
        self._delete("events", {"case_id": f"eq.{cid}"})

        if findings:
            f_rows = [
                {
                    "id": to_uuid(f.id),
                    "case_id": cid,
                    "type": f.type,
                    "severity": f.severity,
                    "title": f.title,
                    "explanation": f.explanation,
                    "verification_status": f.verification_status,
                }
                for f in findings
            ]
            self._post("findings", f_rows, prefer="return=minimal")

        if events:
            e_rows = [
                {
                    "id": to_uuid(e.id),
                    "case_id": cid,
                    "event_date": e.date,
                    "date_certain": e.date_certain,
                    "kind": e.kind,
                    "title": e.title,
                    "detail": e.detail,
                    "party": e.party,
                    "disputed": e.disputed,
                }
                for e in events
            ]
            self._post("events", e_rows, prefer="return=minimal")

        links: list[dict[str, Any]] = []
        for f in findings:
            fid = to_uuid(f.id)
            seen_facts: set[str] = set()
            for ref in f.evidence:
                fact_uuid = to_uuid(ref.fact_id)
                if fact_uuid not in seen_facts:
                    seen_facts.add(fact_uuid)
                    links.append({"case_id": cid, "fact_id": fact_uuid, "finding_id": fid, "event_id": None})
            for raw_fid in f.fact_ids:
                fact_uuid = to_uuid(raw_fid)
                if fact_uuid not in seen_facts:
                    seen_facts.add(fact_uuid)
                    links.append({"case_id": cid, "fact_id": fact_uuid, "finding_id": fid, "event_id": None})

        for e in events:
            eid = to_uuid(e.id)
            seen_ev: set[str] = set()
            for ref in e.evidence:
                fact_uuid = to_uuid(ref.fact_id)
                if fact_uuid not in seen_ev:
                    seen_ev.add(fact_uuid)
                    links.append({"case_id": cid, "fact_id": fact_uuid, "finding_id": None, "event_id": eid})

        if links:
            self._post("evidence_links", links, prefer="return=minimal")

    def _evidence_context(self, cid: str) -> tuple[dict[str, Fact], dict[str, Document], list[dict[str, Any]]]:
        facts = {f.id: f for f in self.list_facts(cid)}
        docs = {d.id: d for d in self.list_documents(cid)}
        links = self._get("evidence_links", {"case_id": f"eq.{cid}"})
        return facts, docs, links

    @staticmethod
    def _build_ref(fact: Fact, docs: dict[str, Document]) -> EvidenceRef:
        d = docs.get(fact.document_id)
        return EvidenceRef(
            fact_id=fact.id,
            document_id=fact.document_id,
            document_name=d.filename if d else "(deleted)",
            page=fact.page,
            text=fact.supporting_text,
            field=fact.field,
            value=fact.value,
        )

    def list_findings(self, case_id: str) -> list[Finding]:
        cid = to_uuid(case_id)
        rows = self._get("findings", {"case_id": f"eq.{cid}", "order": "created_at.asc"})
        if not rows:
            return []
        facts, docs, links = self._evidence_context(cid)
        by_finding: dict[str, list[str]] = {}
        for lk in links:
            if lk.get("finding_id"):
                by_finding.setdefault(str(lk["finding_id"]), []).append(str(lk["fact_id"]))
        out: list[Finding] = []
        for r in rows:
            fid = str(r["id"])
            f_ids = by_finding.get(fid, [])
            refs = [self._build_ref(facts[x], docs) for x in f_ids if x in facts]
            out.append(
                Finding(
                    id=fid,
                    case_id=cid,
                    type=r["type"],
                    severity=r["severity"],
                    title=r["title"],
                    explanation=r["explanation"],
                    fact_ids=f_ids,
                    evidence=refs,
                    verification_status=r.get("verification_status", "rule_verified"),
                )
            )
        return out

    def list_events(self, case_id: str) -> list[TimelineEvent]:
        cid = to_uuid(case_id)
        rows = self._get("events", {"case_id": f"eq.{cid}", "order": "event_date.asc.nullslast"})
        if not rows:
            return []
        facts, docs, links = self._evidence_context(cid)
        by_event: dict[str, list[str]] = {}
        for lk in links:
            if lk.get("event_id"):
                by_event.setdefault(str(lk["event_id"]), []).append(str(lk["fact_id"]))
        out: list[TimelineEvent] = []
        for r in rows:
            eid = str(r["id"])
            f_ids = by_event.get(eid, [])
            refs = [self._build_ref(facts[x], docs) for x in f_ids if x in facts]
            out.append(
                TimelineEvent(
                    id=eid,
                    case_id=cid,
                    date=r.get("event_date"),
                    date_certain=bool(r.get("date_certain", True)),
                    kind=r["kind"],
                    title=r["title"],
                    detail=r.get("detail", ""),
                    party=r.get("party", "record"),
                    disputed=bool(r.get("disputed", False)),
                    evidence=refs,
                )
            )
        return out

    def get_gaps(self, case_id: str) -> GapReport | None:
        cid = to_uuid(case_id)
        cases = self._get("cases", {"id": f"eq.{cid}", "limit": "1"})
        if not cases or cases[0].get("status") == "open":
            return None
        docs = self.list_documents(cid)
        return analyze_gaps(docs)
