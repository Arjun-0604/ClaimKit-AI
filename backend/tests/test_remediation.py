"""Regression tests for BUG-001 through BUG-005 (multi-page PDF extraction, verification, classification, gaps, report)."""
from __future__ import annotations

import fitz  # PyMuPDF

from app.models.schemas import DocType, Document, Fact
from app.providers.ai_gemini import RulesOnlyProvider
from app.services.classification import detect_evidence_sections
from app.services.extraction import extract_facts
from app.services.gaps import analyze_gaps
from app.services.ledger import assign_status
from app.services.pipeline import process_document, run_analysis
from app.services.report import build_report_model, render_pdf
from app.services.validation import is_plausible_value


def _build_four_page_dispute_pdf() -> bytes:
    """Create an isolated 4-page synthetic PDF matching real-world multi-section dispute structure."""
    doc = fitz.open()
    pages = [
        (
            "Demo Electronics Store\n"
            "TAX INVOICE\n"
            "Invoice Number: DES-2026-10482\n"
            "Order ID: DEMO-ORD-2026-7821\n"
            "Purchase Date: 10 December 2026\n"
            "Invoice Date: 10 December 2026\n"
            "Customer Name: Arjun Kumar\n"
            "Product:\nNovaBook X14 Laptop\n"
            "Model: NB-X14-2026\n"
            "Quantity: 1\n"
            "Unit Price: ₹54,999\n"
            "Discount: ₹2,000\n"
            "Tax: ₹9,539.82\n"
            "Final Invoice Amount:\n₹62,538.82\n"
            "Payment Status: Paid\n"
            "Payment Method: UPI (fictional transaction)\n"
            "Transaction Reference: DEMO-UPI-20261210-7821\n"
        ),
        (
            "CUSTOMER COMPLAINT\n"
            "Complaint Date: 16 December 2026\n"
            "Complaint Reference: DEMO-CMP-2026-119\n"
            "Complaint Category: Product delivery / refund dispute\n"
            "I purchased the NovaBook X14 Laptop on 10 December 2026. "
            "I expected the product to arrive in acceptable condition. "
            "I contacted the seller and requested a refund, but I have not received confirmation that the refund has been processed.\n"
        ),
        (
            "SELLER RESPONSE\n"
            "Response Date: 18 December 2026\n"
            "Response Reference: DEMO-SELLER-RESP-119\n"
            "Related Complaint Reference: DEMO-CMP-2026-119\n"
            "Our system indicates that the order was marked as delivered on 14 December 2026.\n"
            "We are reviewing the customer's complaint.\n"
            "The refund request has not yet been approved.\n"
        ),
        (
            "EVIDENCE LIMITATIONS\n"
            "- No photograph of the delivered laptop.\n"
            "- No signed proof of delivery.\n"
            "- No independent courier confirmation.\n"
            "- No screenshot of the original refund request.\n"
            "- No bank statement confirming whether a refund was received.\n"
            "- No seller confirmation of a completed refund.\n"
        ),
    ]
    for text in pages:
        page = doc.new_page()
        page.insert_text((50, 50), text, fontsize=11)
    return doc.tobytes()


def test_multipage_extraction_verification_classification_gaps_and_report(client):
    pdf_bytes = _build_four_page_dispute_pdf()
    cid = client.post("/api/cases", json={"title": "Laptop Refund Test"}).json()["id"]
    up = client.post(
        f"/api/cases/{cid}/documents",
        files=[("files", ("ClaimKitAI_Sample_Laptop_Invoice_and_Dispute.pdf", pdf_bytes, "application/pdf"))],
    )
    assert up.status_code == 201
    doc_meta = up.json()["documents"][0]
    assert doc_meta["page_count"] == 4
    assert doc_meta["doc_type"] == "invoice"

    res = client.post(f"/api/cases/{cid}/analyze")
    assert res.status_code == 200
    assert res.json()["score"] == 45

    facts = client.get(f"/api/cases/{cid}/facts").json()
    by_field = {f["field"]: f for f in facts if f["field"] != "important_statement"}

    # BUG-001: accurate extraction
    assert by_field["invoice_number"]["value"] == "DES-2026-10482"
    assert by_field["order_id"]["value"] == "DEMO-ORD-2026-7821"
    assert by_field["product_name"]["value"] == "NovaBook X14 Laptop"
    assert by_field["seller_name"]["value"] == "Demo Electronics Store"
    assert by_field["purchase_date"]["normalized_value"] == "2026-12-10"
    assert by_field["purchase_amount"]["normalized_value"] == "62538.82"
    assert by_field["payment_method"]["value"] == "UPI"
    assert by_field["payment_reference"]["value"] == "DEMO-UPI-20261210-7821"
    assert by_field["complaint_date"]["normalized_value"] == "2026-12-16"
    assert by_field["seller_response_date"]["normalized_value"] == "2026-12-18"

    # BUG-002: proper verification & attribution
    assert by_field["payment_reference"]["status"] == "verified"
    assert by_field["seller_name"]["status"] == "verified"
    assert by_field["payment_method"]["status"] == "verified"
    assert by_field["complaint_date"]["status"] == "user_claim"
    assert by_field["seller_response_date"]["status"] == "seller_claim"
    seller_stmts = [f for f in facts if f["field"] == "important_statement" and f["page"] == 3]
    assert seller_stmts and all(s["status"] == "seller_claim" for s in seller_stmts)

    # BUG-003 & BUG-004: page-level categories + 45/100 completeness score
    gaps = client.get(f"/api/cases/{cid}/gaps").json()
    assert gaps["score"] == 45
    by_key = {it["key"]: it for it in gaps["items"]}
    assert by_key["invoice"]["status"] == "found" and by_key["invoice"]["page_refs"][0]["page"] == 1
    assert by_key["complaint"]["status"] == "found" and by_key["complaint"]["page_refs"][0]["page"] == 2
    assert by_key["seller_response"]["status"] == "found" and by_key["seller_response"]["page_refs"][0]["page"] == 3
    assert by_key["warranty"]["status"] == "missing"
    assert by_key["payment"]["status"] == "missing"
    assert by_key["defect"]["status"] == "missing"

    # Contradictions: 0 high-severity contradictions (missing evidence != contradiction)
    findings = client.get(f"/api/cases/{cid}/findings").json()
    assert not any(f["severity"] == "high" for f in findings)

    # Timeline ordering & idempotency across re-analysis
    tl1 = client.get(f"/api/cases/{cid}/timeline").json()
    assert [e["date"] for e in tl1] == ["2026-12-10", "2026-12-16", "2026-12-18"]
    client.post(f"/api/cases/{cid}/analyze")
    tl2 = client.get(f"/api/cases/{cid}/timeline").json()
    facts2 = client.get(f"/api/cases/{cid}/facts").json()
    assert len(tl2) == len(tl1)
    assert len(facts2) == len(facts)

    # BUG-005: report preview & PDF match canonical facts
    rep = client.get(f"/api/cases/{cid}/report?lang=en").json()
    assert rep["product"]["name"] == "NovaBook X14 Laptop"
    assert rep["product"]["seller"] == "Demo Electronics Store"
    assert rep["purchase"]["date"] == "10 December 2026"
    assert "62,538.82" in rep["purchase"]["amount"]
    assert rep["gaps"]["score"] == 45
    pdf_resp = client.get(f"/api/cases/{cid}/report.pdf?lang=en")
    assert pdf_resp.status_code == 200 and pdf_resp.content.startswith(b"%PDF")


def test_implausible_values_cannot_be_marked_verified():
    assert is_plausible_value("payment_reference", "erence") is False
    assert is_plausible_value("seller_name", "RESP-119") is False
    assert is_plausible_value("payment_method", "UPI\nTransaction Reference: DEMO-123") is False

    doc = Document(
        case_id="case_x",
        user_id="u1",
        filename="inv.pdf",
        stored_path="x",
        mime_type="application/pdf",
        size_bytes=10,
        sha256="0" * 64,
        doc_type=DocType.invoice,
        status="processed",
        pages=["Transaction Reference: erence\nSeller: RESP-119"],
        page_count=1,
        text_source="pdf_text",
    )
    bad_ref = Fact(
        case_id="case_x",
        document_id=doc.id,
        field="payment_reference",
        value="erence",
        supporting_text="Transaction Reference: erence",
        page=1,
        confidence=0.95,
        asserted_by="record",
    )
    assign_status(bad_ref, doc)
    assert bad_ref.status == "unverified"
    assert bad_ref.confidence <= 0.45


def test_colonless_pdf_table_layout_and_page4_attribution(client):
    """Exact layout from PyMuPDF table extraction (labels and values on adjacent lines, no colons)."""
    pages = [
        (
            "LAPTOP PURCHASE INVOICE AND TRANSACTION RECORD\n"
            "1. Seller and Customer Information\n"
            "Seller Name\nDemo Electronics Store (fictional entity)\n"
            "Product Name\nNovaBook X14 Laptop\n"
            "Invoice Number\nDES-2026-10482\n"
            "Order ID\nDEMO-ORD-2026-7821\n"
            "Purchase Date\n10 December 2026\n"
            "Payment Method\nUPI (fictional transaction)\n"
            "Transaction Reference\nDEMO-UPI-20261210-7821\n"
            "Final Invoice Amount\n₹62,538.82\n"
        ),
        (
            "5. Customer Complaint Record\n"
            "Complaint Date\n16 December 2026\n"
            "I contacted the seller and requested a refund.\n"
        ),
        (
            "6. Seller Response Record\n"
            "Response Date\n18 December 2026\n"
            "Response Reference\nDEMO-SELLER-RESP-119\n"
            "The refund request has not yet been approved.\n"
        ),
        (
            "8. Important Evidence Limitations (Intentional Gaps)\n"
            "1. No photograph of the delivered laptop.\n"
            "5. No bank statement confirming whether a refund was received.\n"
            "6. No seller confirmation of a completed refund.\n"
            "9. Testing Scope Declaration\n"
            "Contains zero real personal data.\n"
        ),
    ]
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((50, 50), text, fontsize=11)
    pdf_bytes = doc.tobytes()

    cid = client.post("/api/cases", json={"title": "Laptop Table Layout Test"}).json()["id"]
    up = client.post(f"/api/cases/{cid}/documents", files=[("files", ("table_layout.pdf", pdf_bytes, "application/pdf"))])
    assert up.status_code == 201
    assert client.post(f"/api/cases/{cid}/analyze").status_code == 200

    facts = client.get(f"/api/cases/{cid}/facts").json()
    by_field = {f["field"]: f for f in facts if f["field"] != "important_statement"}
    assert by_field["invoice_number"]["value"] == "DES-2026-10482"
    assert by_field["order_id"]["value"] == "DEMO-ORD-2026-7821"
    assert by_field["product_name"]["value"] == "NovaBook X14 Laptop"
    assert by_field["seller_name"]["value"] == "Demo Electronics Store"
    assert by_field["purchase_amount"]["normalized_value"] == "62538.82"
    assert by_field["payment_method"]["value"] == "UPI"
    assert by_field["payment_reference"]["value"] == "DEMO-UPI-20261210-7821"

    # Page 4 limitations/scope must NOT be tagged as seller_claim.
    p4_seller_claims = [f for f in facts if f["page"] == 4 and f["status"] == "seller_claim"]
    assert p4_seller_claims == []

    # Report summary & product/purchase sections match sourced facts.
    rep = client.get(f"/api/cases/{cid}/report?lang=en").json()
    assert rep["product"]["name"] == "NovaBook X14 Laptop"
    assert rep["product"]["seller"] == "Demo Electronics Store"
    assert "Product: NovaBook X14 Laptop" in rep["summary"]["en"]
    assert "Seller: Demo Electronics Store" in rep["summary"]["en"]

    # Summary trust wording distinguishes grounded vs verified vs claims.
    summary = client.get(f"/api/cases/{cid}/summary").json()
    assert "source-grounded" in summary["executive_summary"]
    assert "verified" in summary["executive_summary"]
    assert "party claims" in summary["executive_summary"]
    assert "unverified" in summary["executive_summary"]
