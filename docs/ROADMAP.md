# Roadmap (what to do next, in priority order)

## Before the hackathon demo
1. **Check the real problem statement** once organisers release it; ClaimKit AI was chosen before it was known.
2. **Have a Tamil speaker review** the Tamil summary wording (`services/report.py: summary_text`).
3. **Add your Gemini key** and test with 3-4 of your own messy (fictional) documents; watch Settings and the "Extraction notes" box for rejected facts.
4. **Test OCR on phone photos** of paper invoices. Tesseract is only verified on a clean render; if accuracy is poor, enable Gemini vision (`describe_image`) or add PaddleOCR as another `OCRProvider`.
5. Rehearse the 60-second demo in README §3. Keep "Load demo case" as the fallback.

## Production hardening
1. **`SupabaseRepository`** implementing `db/store.py: Repository` against `database/schema.sql` (the schema has never been run against a live project: expect small fixes). Use the service-role key server-side only.
2. **`SupabaseStorage`** implementing `providers/base.py: StorageProvider` (private bucket `case-documents`, path `<user_id>/<case_id>/<file>`; the policies are in the schema).
3. Move analysis to a background task for large uploads (currently synchronous: fine for a few documents).
4. Persist `evidence_links` (finding/event → fact) in the DB; today they are embedded in each finding/event.
5. Rate limiting and per-user storage quotas.

## Extraction quality
* More label variants and non-English invoices (Tamil/Hindi), GST invoice line-item parsing, multiple products per invoice.
* Per-field bounding boxes for scanned documents so the viewer can highlight on the image (today: highlight in extracted text).
* A labelled test set of real (anonymised) documents with precision/recall numbers for judges.

## Product
* Dispute letter / consumer-forum complaint draft generated from verified facts only (clearly marked as a draft).
* Additional dispute types: refund deadlines, return windows, delivery delays.
* Email/WhatsApp export import.
