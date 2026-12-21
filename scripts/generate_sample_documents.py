"""Generate the FICTIONAL demo documents (no real people, businesses or data).

Run from the repo root:  python scripts/generate_sample_documents.py
Creates:
  sample_documents/demo_case/       - the NovaBook X14 dispute (contradiction demo)
  sample_documents/consistent_case/ - a clean case with no contradictions (false-positive testing)
"""
from __future__ import annotations

from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

ROOT = Path(__file__).resolve().parents[1] / "sample_documents"


def _doc(path: Path, title: str, lines: list[str], accent=colors.HexColor("#0B1F3A")) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    c = canvas.Canvas(str(path), pagesize=A4)
    w, h = A4
    c.setFillColor(accent)
    c.rect(0, h - 28 * mm, w, 28 * mm, stroke=0, fill=1)
    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 18)
    c.drawString(18 * mm, h - 17 * mm, title)
    c.setFillColor(colors.black)
    c.setFont("Helvetica", 11)
    y = h - 42 * mm
    for line in lines:
        if line == "":
            y -= 6 * mm
            continue
        if line.startswith("#"):
            c.setFont("Helvetica-Bold", 12)
            c.drawString(18 * mm, y, line.lstrip("# "))
            c.setFont("Helvetica", 11)
        else:
            c.drawString(18 * mm, y, line)
        y -= 7 * mm
    c.setFont("Helvetica-Oblique", 8)
    c.setFillColor(colors.grey)
    c.drawString(18 * mm, 12 * mm, "SYNTHETIC DEMO DOCUMENT - fictional business and customer, created for ClaimKit AI demonstrations.")
    c.save()


def invoice(path: Path, date_s: str, total: str, expiry: str) -> None:
    _doc(path, "TAX INVOICE", [
        "NovaTech Retail Pvt Ltd (fictional)", "GSTIN: 00AAAAA0000A0Z0 (sample)", "",
        "Invoice No: NTR/2026/004512", f"Invoice Date: {date_s}", "Sold By: NovaTech Retail Pvt Ltd", "Customer: Demo Customer", "",
        "# Items",
        "Product: NovaBook X14 Laptop (16GB / 512GB)", "Quantity: 1", "Subtotal: Rs. 46,602", "GST (18%): Rs. 8,388",
        f"Grand Total: {total}", "Payment Method: UPI", "",
        "# Warranty", f"1 year limited warranty. Warranty valid until {expiry}.",
    ])


def warranty(path: Path, expiry: str) -> None:
    _doc(path, "WARRANTY CERTIFICATE", [
        "NovaTech Retail Pvt Ltd (fictional)", "",
        "Product: NovaBook X14 Laptop", "Serial Number: NBX14-DEMO-000123", "Date of Purchase: 10 May 2026", "",
        "# Warranty terms",
        "Warranty Period: 12 months from the date of purchase.", f"Warranty valid until {expiry}.",
        "Covered under warranty: manufacturing defects in display, keyboard, battery and mainboard.",
        "Not covered: physical damage and liquid damage.",
    ], accent=colors.HexColor("#15803D"))


def payment(path: Path, amount: str) -> None:
    _doc(path, "PAYMENT RECEIPT", [
        "Payment Successful", "", "Payment Date: 10 May 2026", f"Amount Paid: {amount}", "Payment Method: UPI",
        "Transaction ID: UPI202605100048213", "Paid To: NovaTech Retail Pvt Ltd",
    ], accent=colors.HexColor("#1D4ED8"))


def seller_response(path: Path) -> None:
    _doc(path, "Seller Response", [
        "From: NovaTech Customer Care (fictional)", "Date: 5 November 2026", "Subject: Your warranty claim for NovaBook X14", "",
        "Dear Customer,", "",
        "Regarding your complaint dated 2 November 2026 about screen flickering on your NovaBook X14,",
        "we have reviewed your claim. Our records show that the warranty expired on October 31, 2026.",
        "We regret that we are unable to repair or replace the device free of charge.", "",
        "Regards,", "NovaTech Customer Care",
    ], accent=colors.HexColor("#C2410C"))


def build() -> None:
    demo = ROOT / "demo_case"
    invoice(demo / "1_invoice_novabook_x14.pdf", "10 May 2026", "Rs. 54,990", "9 May 2027")
    warranty(demo / "2_warranty_certificate_novabook_x14.pdf", "9 May 2027")
    seller_response(demo / "3_seller_response.pdf")

    ok = ROOT / "consistent_case"
    invoice(ok / "1_invoice.pdf", "10 May 2026", "Rs. 54,990", "9 May 2027")
    warranty(ok / "2_warranty_certificate.pdf", "9 May 2027")
    payment(ok / "3_payment_receipt.pdf", "Rs. 54,990")
    print("Sample documents written to", ROOT)


if __name__ == "__main__":
    build()
