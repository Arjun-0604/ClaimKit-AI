"""Unit tests for dates, extraction accuracy, the verification engine and gap scoring."""
from datetime import date

from app.models.schemas import DocType
from app.providers.ai_gemini import RulesOnlyProvider
from app.services.contradictions import detect_contradictions
from app.services.dateparse import expected_warranty_end, find_dates, fmt_amount, parse_amount
from app.services.extraction import extract_facts
from app.services.gaps import analyze_gaps
from app.services.timeline import build_timeline
from tests.conftest import make_doc

AI = RulesOnlyProvider()

INVOICE = """TAX INVOICE
Invoice Date: 10 May 2026
Sold By: NovaTech Retail
Product: NovaBook X14 Laptop
Subtotal: Rs. 46,602
GST (18%): Rs. 8,388
Grand Total: Rs. 54,990
1 year limited warranty. Warranty valid until 9 May 2027."""
WARRANTY = """WARRANTY CERTIFICATE
Product: NovaBook X14 Laptop
Date of Purchase: 10 May 2026
Warranty Period: 12 months from the date of purchase.
Warranty valid until 9 May 2027."""
SELLER = """From: Care
Date: 5 November 2026

Dear Customer,

Regarding your complaint dated 2 November 2026 about screen flickering, we have reviewed your claim.
Our records show that the warranty expired on October 31, 2026. We are unable to repair it free of charge."""


def run(docs):
    facts = []
    for d in docs:
        f, _ = extract_facts(d, AI)
        facts.extend(f)
    by_id = {d.id: d for d in docs}
    return facts, by_id, detect_contradictions("case_t", facts, by_id)


# ---- dates & amounts -------------------------------------------------------------------------------------
def test_date_formats():
    assert find_dates("on May 10, 2026")[0].value == date(2026, 5, 10)
    assert find_dates("on 10th May 2026")[0].value == date(2026, 5, 10)
    assert find_dates("on 2026-05-10")[0].value == date(2026, 5, 10)
    d = find_dates("on 10/05/2026")[0]
    assert d.value == date(2026, 5, 10) and d.ambiguous  # dd/mm/yyyy, flagged ambiguous
    assert find_dates("on 31/05/2026")[0].ambiguous is False
    assert find_dates("no dates here") == []
    assert find_dates("30 February 2026") == []  # impossible date is rejected


def test_amounts_and_formatting():
    assert str(parse_amount("Rs. 54,990")) == "54990"
    assert str(parse_amount("₹1,23,456.50")) == "123456.50"
    assert fmt_amount("54990.00") == "₹54,990"
    assert fmt_amount("123456.00") == "₹1,23,456"


def test_warranty_end_math():
    assert expected_warranty_end(date(2026, 5, 10), 12) == date(2027, 5, 9)
    assert expected_warranty_end(date(2026, 1, 31), 1) == date(2026, 2, 27)  # month-end clamp


# ---- extraction accuracy -----------------------------------------------------------------------------------
def test_extraction_accuracy_on_demo_style_documents():
    inv = make_doc(DocType.invoice, INVOICE, "inv.pdf")
    facts, _ = extract_facts(inv, AI)
    got = {f.field: f.normalized_value or f.value for f in facts if f.field != "important_statement"}
    assert got["purchase_date"] == "2026-05-10"
    assert got["purchase_amount"] == "54990.00"  # grand total, NOT subtotal or GST
    assert got["warranty_expiry_date"] == "2027-05-09"
    assert got["warranty_duration_months"] == "12"
    assert got["seller_name"] == "NovaTech Retail"
    assert got["product_name"] == "NovaBook X14 Laptop"
    assert all(f.status == "verified" for f in facts)


def test_every_fact_is_grounded_in_its_source_text():
    docs = [make_doc(DocType.invoice, INVOICE), make_doc(DocType.seller_response, SELLER, "s.pdf")]
    for d in docs:
        facts, _ = extract_facts(d, AI)
        assert facts
        for f in facts:
            page = d.pages[f.page - 1]
            assert f.supporting_text.split()[0] in page
            assert f.char_start is not None and f.char_end is not None
            assert "".join(page[f.char_start:f.char_end].split()) == "".join(f.supporting_text.split())


def test_nothing_is_invented_when_fields_are_absent():
    facts, _ = extract_facts(make_doc(DocType.invoice, "Thank you for shopping with us."), AI)
    assert facts == []


def test_seller_facts_are_claims_not_verified():
    facts, _ = extract_facts(make_doc(DocType.seller_response, SELLER, "s.pdf"), AI)
    assert facts and all(f.status in {"seller_claim"} for f in facts)


# ---- LLM output is untrusted -------------------------------------------------------------------------------
class FakeLLM:
    name = "fake"

    def available(self):
        return True

    def extract_facts(self, doc_type, pages):
        return [
            {"field": "purchase_amount", "value": "Rs. 99,999", "supporting_text": "Grand Total: Rs. 99,999", "page": 1, "confidence": 0.99},  # fabricated
            {"field": "payment_method", "value": "UPI", "supporting_text": "Payment Method: UPI", "page": 1, "confidence": 0.9},  # real
            {"field": "bogus_field", "value": "x", "supporting_text": "Payment Method: UPI", "page": 1},
            {"field": "payment_date", "value": "not a date", "supporting_text": "Payment Method: UPI", "page": 1},
        ]

    def classify(self, f, t):
        return None

    def describe_image(self, b, m):
        return ""


def test_llm_cannot_inject_ungrounded_or_invalid_facts():
    doc = make_doc(DocType.invoice, "Invoice Date: 10 May 2026\nPayment Method: UPI")
    facts, warnings = extract_facts(doc, FakeLLM())
    fields = {f.field: f for f in facts}
    assert "purchase_amount" not in fields  # fabricated quote not in document -> rejected
    assert "bogus_field" not in fields
    assert "payment_date" not in fields
    assert any("ungrounded" in w for w in warnings)
    assert fields["payment_method"].extraction_method in {"rule", "gemini"}


# ---- verification engine -----------------------------------------------------------------------------------
def test_demo_contradiction_is_detected_with_sources():
    docs = [make_doc(DocType.invoice, INVOICE, "inv.pdf"), make_doc(DocType.warranty_certificate, WARRANTY, "war.pdf"), make_doc(DocType.seller_response, SELLER, "sel.pdf")]
    facts, by_id, findings = run(docs)
    f = next(x for x in findings if x.type == "seller_statement_contradicts_record")
    assert f.severity == "high" and f.verification_status == "rule_verified"
    assert {e.document_name for e in f.evidence} == {"inv.pdf", "war.pdf", "sel.pdf"}
    assert any("31 October 2026" in e.text or "October 31, 2026" in e.text for e in f.evidence)
    assert "190 days" in f.explanation
    seller_fact = next(x for x in facts if x.field == "warranty_expiry_date" and x.asserted_by == "seller")
    assert seller_fact.status == "contradicted"
    # the records themselves stay verified: the seller's claim is what is disputed
    assert all(x.status == "verified" for x in facts if x.field == "warranty_expiry_date" and x.asserted_by == "record")
    cov = next(x for x in findings if x.type == "coverage_assessment")
    assert "within the documented warranty period" in cov.explanation and "not legal advice" in cov.explanation


def test_no_false_positives_on_consistent_documents():
    pay = "PAYMENT RECEIPT\nPayment Date: 10 May 2026\nAmount Paid: Rs. 54,990\nPayment Method: UPI\nTransaction ID: UPI202605100048213"
    docs = [make_doc(DocType.invoice, INVOICE, "inv.pdf"), make_doc(DocType.warranty_certificate, WARRANTY, "war.pdf"), make_doc(DocType.payment_proof, pay, "pay.pdf")]
    _, _, findings = run(docs)
    assert [f for f in findings if f.severity in {"high", "medium"}] == []


def test_amount_mismatch_detected():
    pay = "Payment Date: 10 May 2026\nAmount Paid: Rs. 49,990\nPayment Method: UPI"
    _, _, findings = run([make_doc(DocType.invoice, INVOICE, "inv.pdf"), make_doc(DocType.payment_proof, pay, "pay.pdf")])
    f = next(x for x in findings if x.type == "amount_mismatch")
    assert "₹5,000" in f.explanation


def test_conflicting_purchase_dates_detected():
    war = WARRANTY.replace("10 May 2026", "12 May 2026")
    _, _, findings = run([make_doc(DocType.invoice, INVOICE, "inv.pdf"), make_doc(DocType.warranty_certificate, war, "war.pdf")])
    assert any(x.type == "conflicting_purchase_date" for x in findings)


def test_conflicting_record_expiry_dates_detected():
    war = WARRANTY.replace("9 May 2027", "9 August 2027")
    _, _, findings = run([make_doc(DocType.invoice, INVOICE, "inv.pdf"), make_doc(DocType.warranty_certificate, war, "war.pdf")])
    assert any(x.type == "conflicting_warranty_expiry_date" and x.severity == "high" for x in findings)


def test_warranty_period_inconsistent_with_duration():
    war = WARRANTY.replace("9 May 2027", "9 August 2027")
    inv = INVOICE.replace("Warranty valid until 9 May 2027.", "")
    _, _, findings = run([make_doc(DocType.invoice, inv, "inv.pdf"), make_doc(DocType.warranty_certificate, war, "war.pdf")])
    assert any(x.type == "warranty_period_inconsistent" for x in findings)


def test_event_order_violation_detected():
    complaint = "Complaint Date: 1 May 2026\nDefect reported on 2 May 2026\nThe screen is defective and I want a replacement under warranty."
    _, _, findings = run([make_doc(DocType.invoice, INVOICE, "inv.pdf"), make_doc(DocType.complaint_record, complaint, "c.pdf")])
    assert any(x.type == "inconsistent_event_dates" for x in findings)


def test_coverage_after_expiry_is_flagged_without_legal_conclusion():
    complaint = "Complaint Date: 10 June 2027\nDefect reported on 9 June 2027\nThe screen stopped working and I request a repair under warranty."
    _, _, findings = run([make_doc(DocType.invoice, INVOICE, "inv.pdf"), make_doc(DocType.warranty_certificate, WARRANTY, "war.pdf"), make_doc(DocType.complaint_record, complaint, "c.pdf")])
    cov = next(x for x in findings if x.type == "coverage_assessment")
    assert cov.severity == "medium" and "not legal advice" in cov.explanation


def test_rerun_after_correction_clears_contradiction():
    docs = [make_doc(DocType.invoice, INVOICE, "inv.pdf"), make_doc(DocType.warranty_certificate, WARRANTY.replace("10 May 2026", "12 May 2026"), "war.pdf")]
    facts, by_id, findings = run(docs)
    assert any(x.type == "conflicting_purchase_date" for x in findings)
    wrong = next(f for f in facts if f.field == "purchase_date" and f.value == "12 May 2026")
    wrong.value, wrong.normalized_value, wrong.status = "10 May 2026", "2026-05-10", "user_corrected"
    findings2 = detect_contradictions("case_t", facts, by_id)
    assert not any(x.type == "conflicting_purchase_date" for x in findings2)


# ---- timeline & gaps -------------------------------------------------------------------------------------------
def test_timeline_is_chronological_with_sources_and_disputes():
    docs = [make_doc(DocType.invoice, INVOICE, "inv.pdf"), make_doc(DocType.warranty_certificate, WARRANTY, "war.pdf"), make_doc(DocType.seller_response, SELLER, "sel.pdf")]
    facts, by_id, _ = run(docs)
    events = build_timeline("case_t", facts, by_id)
    dates = [e.date for e in events]
    assert dates == sorted(dates)
    assert all(e.evidence for e in events)
    assert any(e.disputed and e.party == "seller" for e in events)


def test_gap_score_formula():
    docs = [make_doc(DocType.invoice, INVOICE), make_doc(DocType.warranty_certificate, WARRANTY)]
    g = analyze_gaps(docs)
    assert g.score == 45 and sum(i.weight for i in g.items) == 100
    assert {i.key for i in g.items if i.status == "missing"} == {"payment", "defect", "complaint", "seller_response"}
    assert "not a probability" in g.disclaimer.lower()
    assert analyze_gaps([]).score == 0
    full = docs + [make_doc(t, "x") for t in (DocType.payment_proof, DocType.defect_evidence, DocType.complaint_record, DocType.seller_response)]
    assert analyze_gaps(full).score == 100
