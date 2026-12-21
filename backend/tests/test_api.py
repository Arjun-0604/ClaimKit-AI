"""Integration + security tests through the real FastAPI app."""
import io
from dataclasses import replace

import jwt
import pytest

from app.core import security
from app.core.security import CurrentUser, get_current_user, safe_filename, sha256_bytes
from app.main import app
from app.services.redaction import mask_reference, redact
from tests.conftest import CONSISTENT, DEMO


def make_case(client, title="Test case"):
    r = client.post("/api/cases", json={"title": title})
    assert r.status_code == 201
    return r.json()["id"]


def upload(client, case_id, path):
    with open(path, "rb") as fh:
        return client.post(f"/api/cases/{case_id}/documents", files=[("files", (path.name, fh.read(), "application/pdf"))])


def load_demo(client):
    r = client.post("/api/demo/load")
    assert r.status_code == 201
    return r.json()["case_id"]


# ---- end-to-end demo workflow ------------------------------------------------------------------------------------
def test_demo_end_to_end(client):
    cid = load_demo(client)
    findings = client.get(f"/api/cases/{cid}/findings").json()
    assert any(f["type"] == "seller_statement_contradicts_record" and f["severity"] == "high" for f in findings)
    assert any(f["type"] == "missing_evidence" and "payment" in f["title"].lower() for f in findings)
    tl = client.get(f"/api/cases/{cid}/timeline").json()
    assert [e["date"] for e in tl] == sorted(e["date"] for e in tl)
    assert client.get(f"/api/cases/{cid}/gaps").json()["score"] == 55
    prev = client.get(f"/api/cases/{cid}/report?lang=both").json()
    assert prev["summary"]["ta"] and prev["findings"] and prev["documents"][0]["sha256"]
    pdf = client.get(f"/api/cases/{cid}/report.pdf?lang=en")
    assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF") and pdf.headers["content-type"] == "application/pdf"
    assert client.get(f"/api/cases/{cid}").json()["case"]["status"] == "report_ready"


def test_consistent_case_has_no_contradictions(client):
    cid = make_case(client)
    for p in sorted(CONSISTENT.glob("*.pdf")):
        assert upload(client, cid, p).status_code == 201
    assert client.post(f"/api/cases/{cid}/analyze").status_code == 200
    findings = client.get(f"/api/cases/{cid}/findings").json()
    assert [f for f in findings if f["severity"] == "high"] == []


def test_report_requires_analysis(client):
    cid = make_case(client)
    assert client.get(f"/api/cases/{cid}/report").status_code == 409
    assert client.post(f"/api/cases/{cid}/analyze").status_code == 400  # nothing uploaded


def test_manual_correction_reruns_verification(client):
    cid = load_demo(client)
    facts = client.get(f"/api/cases/{cid}/facts").json()
    seller_fact = next(f for f in facts if f["field"] == "warranty_expiry_date" and f["asserted_by"] == "seller")
    assert client.patch(f"/api/facts/{seller_fact['id']}", json={"value": "not a date"}).status_code == 422
    r = client.patch(f"/api/facts/{seller_fact['id']}", json={"value": "9 May 2027"})
    assert r.status_code == 200 and r.json()["fact"]["status"] == "user_corrected"
    findings = client.get(f"/api/cases/{cid}/findings").json()
    assert not any(f["type"] == "seller_statement_contradicts_record" for f in findings)
    # corrections survive a full re-analysis
    client.post(f"/api/cases/{cid}/analyze")
    facts = client.get(f"/api/cases/{cid}/facts").json()
    assert any(f["id"] == seller_fact["id"] and f["status"] == "user_corrected" for f in facts)


def test_deleting_document_removes_its_evidence_and_stale_results(client):
    cid = load_demo(client)
    docs = client.get(f"/api/cases/{cid}/documents").json()
    seller_doc = next(d for d in docs if "seller" in d["filename"])
    assert client.delete(f"/api/documents/{seller_doc['id']}").status_code == 204
    assert all(f["document_id"] != seller_doc["id"] for f in client.get(f"/api/cases/{cid}/facts").json())
    assert client.get(f"/api/cases/{cid}/findings").json() == []  # stale findings cleared until re-analysis
    assert client.get(f"/api/documents/{seller_doc['id']}/file").status_code == 404


def test_delete_case_removes_files_and_data(client):
    cid = load_demo(client)
    doc_id = client.get(f"/api/cases/{cid}/documents").json()[0]["id"]
    assert client.delete(f"/api/cases/{cid}").status_code == 204
    assert client.get(f"/api/cases/{cid}").status_code == 404
    assert client.get(f"/api/documents/{doc_id}/file").status_code == 404


# ---- upload security ----------------------------------------------------------------------------------------------
def test_upload_rejects_bad_type_wrong_magic_empty_and_oversize(client, monkeypatch):
    cid = make_case(client)
    pdf = (DEMO / "1_invoice_novabook_x14.pdf").read_bytes()
    files = [
        ("files", ("virus.exe", b"MZ....", "application/octet-stream")),
        ("files", ("fake.pdf", b"this is not a pdf", "application/pdf")),
        ("files", ("empty.pdf", b"", "application/pdf")),
        ("files", ("../../evil.pdf", pdf, "application/pdf")),
    ]
    r = client.post(f"/api/cases/{cid}/documents", files=files)
    body = r.json()
    reasons = {x["filename"]: x["reason"] for x in body["rejected"]}
    assert "virus.exe" in reasons and "not allowed" in reasons["virus.exe"]
    assert "does not match" in reasons["fake.pdf"]
    assert len(body["rejected"]) == 3
    assert [d["filename"] for d in body["documents"]] == ["evil.pdf"]  # path traversal stripped from the name

    from app.core import config

    monkeypatch.setattr(security, "settings", replace(config.settings, max_upload_mb=0))
    r = client.post(f"/api/cases/{cid}/documents", files=[("files", ("a.pdf", pdf, "application/pdf"))])
    assert r.json()["rejected"] and "limit" in r.json()["rejected"][0]["reason"]


def test_safe_filename_and_hash():
    assert safe_filename("../../etc/passwd") == "passwd"
    assert safe_filename("a b<c>.pdf") == "a b_c_.pdf"
    assert sha256_bytes(b"abc") == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"


def test_stored_hash_matches_uploaded_bytes(client):
    cid = make_case(client)
    p = DEMO / "1_invoice_novabook_x14.pdf"
    doc = upload(client, cid, p).json()["documents"][0]
    assert doc["sha256"] == sha256_bytes(p.read_bytes())
    assert "stored_path" not in doc and "pages" not in doc  # internals never exposed


def test_document_without_text_needs_manual_text(client):
    from PIL import Image

    buf = io.BytesIO()
    Image.new("RGB", (40, 40), "white").save(buf, "PNG")
    cid = make_case(client)
    r = client.post(f"/api/cases/{cid}/documents", files=[("files", ("scan.png", buf.getvalue(), "image/png"))])
    doc = r.json()["documents"][0]
    assert doc["status"] == "needs_text"  # no OCR in tests: reported honestly, not faked
    r = client.put(f"/api/documents/{doc['id']}/text", json={"pages": ["Tax Invoice\nInvoice Date: 10 May 2026\nGrand Total: Rs. 54,990"], "doc_type": "invoice"})
    assert r.status_code == 200 and r.json()["status"] == "processed"
    assert client.post(f"/api/cases/{cid}/analyze").json()["facts"] >= 2


# ---- authentication & isolation --------------------------------------------------------------------------------------
def test_users_cannot_access_each_others_data(client):
    cid = load_demo(client)
    doc_id = client.get(f"/api/cases/{cid}/documents").json()[0]["id"]
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(id="intruder")
    try:
        assert client.get(f"/api/cases/{cid}").status_code == 404
        assert client.get(f"/api/cases/{cid}/findings").status_code == 404
        assert client.get(f"/api/documents/{doc_id}/file").status_code == 404
        assert client.delete(f"/api/documents/{doc_id}").status_code == 404
        assert client.delete(f"/api/cases/{cid}").status_code == 404
        assert client.get("/api/cases").json() == []
        facts_owner = None
    finally:
        app.dependency_overrides.clear()
    facts_owner = client.get(f"/api/cases/{cid}/facts").json()
    app.dependency_overrides[get_current_user] = lambda: CurrentUser(id="intruder")
    try:
        assert client.patch(f"/api/facts/{facts_owner[0]['id']}", json={"value": "x"}).status_code == 404
    finally:
        app.dependency_overrides.clear()


def test_jwt_authentication_enforced_when_secret_configured(client, monkeypatch):
    from app.core import config

    secret = "s" * 40
    monkeypatch.setattr(security, "settings", replace(config.settings, supabase_jwt_secret=secret))
    assert client.get("/api/cases").status_code == 401
    assert client.get("/api/cases", headers={"Authorization": "Bearer garbage"}).status_code == 401
    wrong_aud = jwt.encode({"sub": "u1", "aud": "other"}, secret, algorithm="HS256")
    assert client.get("/api/cases", headers={"Authorization": f"Bearer {wrong_aud}"}).status_code == 401
    forged = jwt.encode({"sub": "u1", "aud": "authenticated"}, "different-secret-" * 3, algorithm="HS256")
    assert client.get("/api/cases", headers={"Authorization": f"Bearer {forged}"}).status_code == 401
    good = jwt.encode({"sub": "u1", "aud": "authenticated"}, secret, algorithm="HS256")
    assert client.get("/api/cases", headers={"Authorization": f"Bearer {good}"}).status_code == 200


def test_validation_and_error_handling(client):
    assert client.post("/api/cases", json={"title": "x"}).status_code == 422  # too short
    assert client.get("/api/cases/nope").status_code == 404
    assert client.get("/api/health").json()["status"] == "ok"
    cid = load_demo(client)
    assert client.get(f"/api/cases/{cid}/report?lang=fr").status_code == 422


def test_security_headers_present(client):
    r = client.get("/api/health")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["cache-control"] == "no-store"


# ---- redaction ------------------------------------------------------------------------------------------------------------
def test_redaction_masks_pii_in_report(client):
    assert "[EMAIL REDACTED]" in redact("mail me at jane.doe@example.com")
    assert "[PHONE REDACTED]" in redact("call +91 98765 43210 now")
    assert "[CARD REDACTED]" in redact("card 4111 1111 1111 1111")
    assert mask_reference("UPI202605100048213") == "*" * 14 + "8213"
    cid = load_demo(client)
    prev = client.get(f"/api/cases/{cid}/report?redact=true").json()
    ref = [e for e in prev["evidence"] if e["field"] == "payment_reference"]
    assert all("202605100048213" not in e["value"] for e in ref)
    pdf = client.get(f"/api/cases/{cid}/report.pdf?redact=true")
    assert pdf.status_code == 200


@pytest.mark.parametrize("lang", ["en", "ta", "both"])
def test_pdf_generates_for_all_languages_even_without_tamil_font(client, lang):
    cid = load_demo(client)
    r = client.get(f"/api/cases/{cid}/report.pdf?lang={lang}")
    assert r.status_code == 200 and r.content.startswith(b"%PDF")


def test_tamil_summary_is_embedded_as_rendered_image(client):
    from app.services.report import render_tamil_image, tamil_font_available

    assert tamil_font_available()
    r = render_tamil_image("வழக்கு சுருக்கம்: இது ஒரு சோதனை.")
    assert r and r[0].startswith(b"\x89PNG") and r[1] > 100 and r[2] > 10
    cid = load_demo(client)
    en = client.get(f"/api/cases/{cid}/report.pdf?lang=en").content
    ta = client.get(f"/api/cases/{cid}/report.pdf?lang=ta").content
    assert len(ta) > len(en)  # the Tamil image really is in the PDF
