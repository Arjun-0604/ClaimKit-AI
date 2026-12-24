"""Case report: a JSON model (used for the in-app preview) and a PDF renderer (ReportLab)."""
from __future__ import annotations

import io
import os
from pathlib import Path
from datetime import datetime, timezone
from decimal import Decimal

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Image, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape

from app.core.config import settings
from app.models.schemas import Case, Document, Fact, Finding, GapReport, TimelineEvent
from app.services.dateparse import fmt_amount, fmt_date
from app.services.redaction import mask_reference, redact
from app.services.timeline import describe_event_date

NAVY = colors.HexColor("#0B1F3A")
GREEN = colors.HexColor("#15803D")
ORANGE = colors.HexColor("#C2410C")
RED = colors.HexColor("#B91C1C")
GREY = colors.HexColor("#475569")
LIGHT = colors.HexColor("#F1F5F9")

DISCLAIMER_EN = (
    "ClaimKit AI organises and cross-checks the documents you provide. File hashes (SHA-256) show a file has not changed "
    "since upload; they do not prove a document is authentic. Findings are based only on the uploaded documents. "
    "This report is not legal advice."
)


# ---------------------------------------------------------------------------------------------------
# Report model
# ---------------------------------------------------------------------------------------------------
def _best(facts: list[Fact], field: str) -> Fact | None:
    cands = [f for f in facts if f.field == field and f.value]
    if not cands:
        return None
    pri = {"user_corrected": 0, "verified": 1, "contradicted": 2, "user_claim": 3, "unverified": 4, "seller_claim": 5}
    return sorted(cands, key=lambda f: (pri.get(f.status, 9), -f.confidence))[0]


def _record_best(facts: list[Fact], field: str) -> Fact | None:
    rec = [f for f in facts if (f.asserted_by == "record" or f.extraction_method == "manual") and f.status != "unverified"]
    return _best(rec, field) or _best([f for f in facts if f.asserted_by == "record" or f.extraction_method == "manual"], field)


def suggested_next_steps(findings: list[Finding], gaps: GapReport) -> list[str]:
    """Template-based suggestions, labelled as AI-generated suggestions (not facts, not legal advice)."""
    steps: list[str] = []
    types = {f.type for f in findings}
    if "seller_statement_contradicts_record" in types:
        steps.append("Send the seller a written notice quoting the warranty certificate and invoice, asking them to correct or justify the warranty expiry date they stated.")
    if "amount_mismatch" in types:
        steps.append("Ask the seller to reconcile the amounts on the invoice and payment record, and keep your bank/UPI statement as the primary proof of payment.")
    if "conflicting_purchase_date" in types or "inconsistent_event_dates" in types:
        steps.append("Check the dates flagged in this report against the original documents; correct any extraction error in ClaimKit AI and obtain a corrected invoice if the seller made the mistake.")
    for it in gaps.items:
        if it.status == "missing":
            steps.append(f"Collect: {it.label}. {it.suggestion}")
    steps.append("Keep all originals and send complaints in writing (email) so there is a dated record.")
    steps.append("If the seller does not resolve the issue, consider the National Consumer Helpline (1915) and, if needed, a consumer commission complaint (e-Daakhil). Please verify current procedures before relying on this.")
    return steps


def summary_text(lang: str, case: Case, facts: list[Fact], findings: list[Finding], gaps: GapReport, n_docs: int) -> str:
    product = (_record_best(facts, "product_name") or _best(facts, "product_name"))
    seller = _record_best(facts, "seller_name") or _best(facts, "seller_name")
    pdate = _record_best(facts, "purchase_date")
    amt = _record_best(facts, "purchase_amount")
    wexp = _record_best(facts, "warranty_expiry_date")
    n_contra = len([f for f in findings if f.severity in {"high", "medium"} and f.type != "missing_evidence" and f.type != "coverage_assessment"])
    n_missing = len([i for i in gaps.items if i.status == "missing"])
    pn = product.value if product else "not found"
    sn = seller.value if seller else "not found"
    if lang == "ta":
        return (
            f"வழக்கு சுருக்கம்: இந்த வழக்கில் {n_docs} ஆவணங்கள் பகுப்பாய்வு செய்யப்பட்டன. தயாரிப்பு: {pn}. விற்பனையாளர்: {sn}. "
            f"வாங்கிய தேதி: {fmt_date(pdate.normalized_value) if pdate else 'தெரியவில்லை'}. "
            f"தொகை: {fmt_amount(amt.normalized_value) if amt else 'தெரியவில்லை'}. "
            f"உத்தரவாத முடிவு தேதி (ஆவணங்களின்படி): {fmt_date(wexp.normalized_value) if wexp else 'தெரியவில்லை'}. "
            f"ஆவணங்களுக்கு இடையே {n_contra} முரண்பாடுகள் கண்டறியப்பட்டன; {n_missing} ஆதார வகைகள் இல்லை. "
            f"ஆவணப் பூர்த்தி மதிப்பெண் {gaps.score}/100 (இது வழக்கில் வெற்றி பெறும் நிகழ்தகவு அல்ல). இது சட்ட ஆலோசனை அல்ல."
        )
    return (
        f"{n_docs} documents were analysed for this case. Product: {pn}. Seller: {sn}. "
        f"Purchase date: {fmt_date(pdate.normalized_value) if pdate else 'not found'}. "
        f"Amount: {fmt_amount(amt.normalized_value) if amt else 'not found'}. "
        f"Warranty valid until (per records): {fmt_date(wexp.normalized_value) if wexp else 'not found'}. "
        f"{n_contra} contradiction(s) or inconsistencies were detected and {n_missing} evidence categor{'y is' if n_missing == 1 else 'ies are'} missing. "
        f"Documentation completeness score: {gaps.score}/100 (this is not a probability of winning a dispute). This is not legal advice."
    )


def build_report_model(case: Case, docs: list[Document], facts: list[Fact], findings: list[Finding], events: list[TimelineEvent],
                       gaps: GapReport, lang: str = "en", do_redact: bool = False) -> dict:
    r = redact if do_redact else (lambda s: s)

    def fact_row(f: Fact) -> dict:
        d = next((d for d in docs if d.id == f.document_id), None)
        value = f.value
        if do_redact and f.field == "payment_reference":
            value = mask_reference(value)
        return {
            "fact_id": f.id, "field": f.field, "value": r(value), "document": d.filename if d else "(deleted)", "page": f.page,
            "supporting_text": r(f.supporting_text) if not (do_redact and f.field == "payment_reference") else "[reference masked]",
            "status": f.status, "confidence": f.confidence, "method": f.extraction_method,
        }

    product = _record_best(facts, "product_name") or _best(facts, "product_name")
    seller = _record_best(facts, "seller_name") or _best(facts, "seller_name")
    info = lambda f: r(f.value) if f else None  # noqa: E731
    pdate, amt = _record_best(facts, "purchase_date"), _record_best(facts, "purchase_amount")
    model = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "language": lang,
        "redacted": do_redact,
        "case": {"id": case.id, "title": case.title, "description": r(case.description)},
        "summary": {"en": summary_text("en", case, facts, findings, gaps, len(docs)), "ta": summary_text("ta", case, facts, findings, gaps, len(docs))},
        "product": {"name": info(product), "seller": info(seller)},
        "purchase": {
            "date": fmt_date(pdate.normalized_value) if pdate else None,
            "amount": fmt_amount(amt.normalized_value) if amt else None,
            "warranty_duration_months": (lambda f: int(f.normalized_value) if f and f.normalized_value else None)(_record_best(facts, "warranty_duration_months")),
            "warranty_expiry_per_records": (lambda f: fmt_date(f.normalized_value) if f else None)(_record_best(facts, "warranty_expiry_date")),
        },
        "timeline": [
            {"date": describe_event_date(e), "title": e.title, "detail": r(e.detail), "party": e.party, "disputed": e.disputed,
             "sources": [f"{x.document_name} p.{x.page}" for x in e.evidence]}
            for e in events
        ],
        "evidence": [fact_row(f) for f in facts if f.field != "important_statement"],
        "statements": [fact_row(f) for f in facts if f.field == "important_statement"],
        "findings": [
            {"id": f.id, "type": f.type, "severity": f.severity, "title": f.title, "explanation": r(f.explanation), "verification_status": f.verification_status,
             "evidence": [{"document": e.document_name, "page": e.page, "text": r(e.text), "fact_id": e.fact_id} for e in f.evidence]}
            for f in findings
        ],
        "gaps": gaps.model_dump(),
        "documents": [{"id": d.id, "filename": d.filename, "type": d.doc_type.value, "sha256": d.sha256, "pages": d.page_count, "uploaded_at": d.uploaded_at} for d in docs],
        "next_steps": suggested_next_steps(findings, gaps),
        "disclaimer": DISCLAIMER_EN,
    }
    return model


# ---------------------------------------------------------------------------------------------------
# PDF rendering
# ---------------------------------------------------------------------------------------------------
def _pdf_safe(s: str) -> str:
    s = (s or "").replace("₹", "Rs. ").replace("–", "-").replace("—", "-").replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')
    return s.encode("latin-1", "replace").decode("latin-1")


def tamil_font_available() -> bool:
    return os.path.exists(settings.tamil_font_path)


def render_tamil_image(text: str, width_mm: float = 174, font_pt: float = 10.5) -> tuple[bytes, float, float] | None:
    """Render Tamil text to a PNG with correct shaping.

    ReportLab cannot shape Indic scripts (vowel signs end up in the wrong place), so the paragraph is laid out by
    PyMuPDF (MuPDF + HarfBuzz) and embedded as an image. Returns (png_bytes, width_pt, height_pt) or None.
    """
    if not tamil_font_available():
        return None
    try:
        import pymupdf

        font = Path(settings.tamil_font_path)
        width_pt = width_mm * 72 / 25.4
        doc = pymupdf.open()
        page = doc.new_page(width=width_pt + 8, height=600)
        css = f"@font-face {{ font-family: TamilFont; src: url({font.name}); }} p {{ font-family: TamilFont; font-size: {font_pt}pt; line-height: 1.5; margin: 0; }}"
        rect = pymupdf.Rect(4, 4, width_pt + 4, 596)
        spare, _scale = page.insert_htmlbox(rect, f"<p>{escape(text)}</p>", css=css, archive=pymupdf.Archive(str(font.parent)))
        if spare < 0:
            return None
        used = 596 - spare + 4
        clip = pymupdf.Rect(0, 0, width_pt + 8, min(600, used + 4))
        pix = page.get_pixmap(dpi=220, clip=clip)
        return pix.tobytes("png"), clip.width, clip.height
    except Exception:  # noqa: BLE001 - a rendering problem must never break the whole report
        return None


def _p(text: str, style: ParagraphStyle) -> Paragraph:
    return Paragraph(escape(_pdf_safe(text)).replace("\n", "<br/>"), style)


def render_pdf(model: dict) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm, topMargin=18 * mm, bottomMargin=16 * mm,
                            title=f"ClaimKit AI Evidence Report - {model['case']['title']}", author="ClaimKit AI")
    ss = getSampleStyleSheet()
    body = ParagraphStyle("body", parent=ss["BodyText"], fontName="Helvetica", fontSize=9.5, leading=13, alignment=TA_LEFT)
    small = ParagraphStyle("small", parent=body, fontSize=8, leading=10.5, textColor=GREY)
    h1 = ParagraphStyle("h1", parent=ss["Title"], fontName="Helvetica-Bold", fontSize=22, textColor=NAVY, alignment=TA_LEFT, spaceAfter=2)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], fontName="Helvetica-Bold", fontSize=13, textColor=NAVY, spaceBefore=12, spaceAfter=4)
    cell = ParagraphStyle("cell", parent=body, fontSize=8.5, leading=11)
    cellb = ParagraphStyle("cellb", parent=cell, fontName="Helvetica-Bold")

    def table(data, widths, header=True):
        t = Table(data, colWidths=widths, repeatRows=1 if header else 0)
        style = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("GRID", (0, 0), (-1, -1), 0.3, colors.HexColor("#CBD5E1")),
                 ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
        if header:
            style += [("BACKGROUND", (0, 0), (-1, 0), NAVY), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
        t.setStyle(TableStyle(style))
        return t

    def hdr(*cols):
        return [Paragraph(f'<font color="white"><b>{escape(c)}</b></font>', cell) for c in cols]

    s: list = []
    s.append(Paragraph("ClaimKit AI", ParagraphStyle("brand", parent=body, fontName="Helvetica-Bold", fontSize=10, textColor=GREEN)))
    s.append(_p("Evidence Report", h1))
    s.append(_p(model["case"]["title"], ParagraphStyle("sub", parent=body, fontSize=12, textColor=GREY)))
    s.append(_p(f"Generated {model['generated_at']} UTC" + ("  |  Personal information redacted (best effort)" if model["redacted"] else ""), small))
    s.append(HRFlowable(width="100%", thickness=1, color=NAVY, spaceBefore=6, spaceAfter=4))

    # 1. Case summary
    s.append(_p("1. Case summary", h2))
    lang = model["language"]
    if lang in {"en", "both"}:
        s.append(_p(model["summary"]["en"], body))
    if lang in {"ta", "both"}:
        rendered = render_tamil_image(model["summary"]["ta"])
        if rendered:
            png, w_pt, h_pt = rendered
            s.append(Spacer(1, 4))
            s.append(Image(io.BytesIO(png), width=w_pt, height=h_pt))
        else:
            s.append(_p("[Tamil summary could not be rendered in this PDF (font file missing). See README, 'Tamil font'. The Tamil text is available in the in-app preview.]", small))
    if model["case"]["description"]:
        s.append(Spacer(1, 4))
        s.append(_p("Consumer's description: " + model["case"]["description"], body))

    # 2-3. Product & purchase
    s.append(_p("2. Product information", h2))
    s.append(table([[Paragraph("<b>Product</b>", cell), _p(model["product"]["name"] or "Not found", cell)],
                    [Paragraph("<b>Seller</b>", cell), _p(model["product"]["seller"] or "Not found", cell)]], [40 * mm, 130 * mm], header=False))
    s.append(_p("3. Purchase information", h2))
    pu = model["purchase"]
    s.append(table([[Paragraph("<b>Purchase date</b>", cell), _p(pu["date"] or "Not found", cell)],
                    [Paragraph("<b>Amount</b>", cell), _p(pu["amount"] or "Not found", cell)],
                    [Paragraph("<b>Warranty duration</b>", cell), _p(f"{pu['warranty_duration_months']} months" if pu["warranty_duration_months"] else "Not found", cell)],
                    [Paragraph("<b>Warranty valid until (per records)</b>", cell), _p(pu["warranty_expiry_per_records"] or "Not found", cell)]],
                   [55 * mm, 115 * mm], header=False))

    # 4. Timeline
    s.append(_p("4. Chronological timeline", h2))
    if model["timeline"]:
        rows = [hdr("Date", "Event", "Party", "Source")]
        for e in model["timeline"]:
            title = e["title"] + (" (DISPUTED)" if e["disputed"] else "")
            rows.append([_p(e["date"], cell), _p(title, cellb if e["disputed"] else cell), _p(e["party"], cell), _p("; ".join(e["sources"]), cell)])
        s.append(table(rows, [38 * mm, 62 * mm, 20 * mm, 50 * mm]))
    else:
        s.append(_p("No dated events could be extracted.", body))

    # 5. Extracted evidence
    s.append(_p("5. Extracted evidence (evidence ledger)", h2))
    rows = [hdr("Field", "Value", "Source", "Status")]
    for e in model["evidence"]:
        rows.append([_p(e["field"].replace("_", " "), cell), _p(e["value"], cell), _p(f"{e['document']} p.{e['page']}", cell), _p(e["status"].replace("_", " "), cell)])
    s.append(table(rows, [38 * mm, 52 * mm, 55 * mm, 25 * mm]))
    if model["statements"]:
        s.append(Spacer(1, 6))
        s.append(_p("Notable statements (quoted from documents; claims are not verified facts):", small))
        for st in model["statements"][:12]:
            s.append(_p(f'"{st["value"]}" - {st["document"]} p.{st["page"]} [{st["status"].replace("_", " ")}]', cell))

    # 6. Contradictions
    s.append(_p("6. Detected contradictions and observations", h2))
    contra = [f for f in model["findings"] if f["type"] != "missing_evidence"]
    if not contra:
        s.append(_p("No contradictions were detected by the verification rules.", body))
    sev_color = {"high": RED, "medium": ORANGE, "low": GREY, "info": GREEN}
    for f in contra:
        block = [Paragraph(f'<font color="{sev_color[f["severity"]].hexval()}"><b>[{f["severity"].upper()}]</b></font> <b>{escape(_pdf_safe(f["title"]))}</b>', body),
                 _p(f["explanation"], body)]
        for ev in f["evidence"]:
            block.append(_p(f'Source: {ev["document"]}, page {ev["page"]}: "{ev["text"]}"', small))
        block.append(Spacer(1, 6))
        s.append(KeepTogether(block))

    # 7. Missing evidence
    s.append(_p("7. Missing evidence and completeness", h2))
    rows = [hdr("Evidence", "Weight", "Status")]
    for it in model["gaps"]["items"]:
        rows.append([_p(it["label"], cell), _p(str(it["weight"]), cell), _p("FOUND" if it["status"] == "found" else "MISSING", cellb)])
    s.append(table(rows, [105 * mm, 20 * mm, 45 * mm]))
    s.append(Spacer(1, 4))
    s.append(_p(f"Documentation completeness score: {model['gaps']['score']} / 100", ParagraphStyle("score", parent=body, fontName="Helvetica-Bold", fontSize=11, textColor=NAVY)))
    s.append(_p(model["gaps"]["formula"], small))
    s.append(_p(model["gaps"]["disclaimer"], small))

    # 8. Source references
    s.append(_p("8. Original source references", h2))
    rows = [hdr("Document", "Type", "SHA-256 (integrity at upload)")]
    for d in model["documents"]:
        rows.append([_p(d["filename"], cell), _p(d["type"].replace("_", " "), cell), _p(d["sha256"], ParagraphStyle("mono", parent=cell, fontName="Courier", fontSize=6.5, leading=8))])
    s.append(table(rows, [55 * mm, 30 * mm, 85 * mm]))

    # 9. Next steps
    s.append(_p("9. Suggested next steps (AI-generated suggestions)", h2))
    for i, step in enumerate(model["next_steps"], 1):
        s.append(_p(f"{i}. {step}", body))
    s.append(Spacer(1, 10))
    s.append(HRFlowable(width="100%", thickness=0.5, color=GREY))
    s.append(_p(model["disclaimer"], small))

    def footer(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GREY)
        canvas.drawString(18 * mm, 9 * mm, "ClaimKit AI - Every Claim Needs Evidence")
        canvas.drawRightString(A4[0] - 18 * mm, 9 * mm, f"Page {d.page}")
        canvas.restoreState()

    doc.build(s, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


__all__ = ["build_report_model", "render_pdf", "tamil_font_available", "Decimal"]
