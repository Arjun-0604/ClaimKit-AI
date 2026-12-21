# Architecture

## Pipeline

```
upload ──► validate (ext, size, magic bytes) ──► SHA-256 ──► storage provider (private)
   │
   ▼
pdf_extraction: PyMuPDF text layer ─► (page has <20 chars?) ─► OCR provider (Tesseract) ─► AI vision fallback
   │                                                         └► still nothing: status "needs_text" (user pastes text)
   ▼
classification: keyword scoring + filename hints ─► doc_type + confidence (user can override)
   │
   ▼
extraction (per document): rules ─► candidates;  optional LLM ─► extra candidates
   │      every candidate passes validation.build_fact():
   │        1. supporting_text must literally appear on the stated page (else REJECTED as ungrounded)
   │        2. value parsed + normalised (ISO date / decimal amount / months); unparseable = rejected
   │        3. Pydantic model validation (known field, ranges, confidence 0-1)
   ▼
Evidence ledger (Fact rows): field, value, normalized_value, supporting_text, page, char span,
                             confidence, status, asserted_by (record|seller|user), extraction_method
   ▼
contradictions.detect_contradictions(): deterministic rules over cited facts ─► Finding(evidence=[source quotes])
timeline.build_timeline():              dated facts ─► ordered events, disputed/uncertain flags
gaps.analyze_gaps():                    document types ─► checklist + score
   ▼
report.build_report_model() ─► JSON preview  ─► report.render_pdf() (ReportLab; Tamil via PyMuPDF image)
```

## Trust model (what "verified" means)

| Status | Meaning |
|---|---|
| `verified` | Read from a **record** document (invoice, warranty, payment) with a text layer or manual text, confidence ≥ 0.8, not contradicted |
| `seller_claim` | A statement by the seller. An assertion, never proof |
| `user_claim` | Provided by the consumer (complaint, defect notes) |
| `unverified` | OCR'd, chat screenshot, unknown document type or low confidence: needs human review |
| `contradicted` | Participates in a detected contradiction |
| `user_corrected` | Edited by the user; original quote and page stay attached |

**The LLM never concludes anything.** It can only propose facts, each of which must quote the document. All conclusions (contradictions, coverage observation, score) come from Python rules in `services/contradictions.py` and `services/gaps.py`. "AI-generated suggestions" (report next steps) are templates, labelled as suggestions.

## Verification rules (services/contradictions.py)

| Rule | Finding type | Severity |
|---|---|---|
| Two different purchase dates | `conflicting_purchase_date` | high |
| Record documents disagree on warranty expiry | `conflicting_warranty_expiry_date` | high |
| Seller's stated expiry ≠ record expiry | `seller_statement_contradicts_record` | high |
| Different amounts (non-seller documents) | `amount_mismatch` | high |
| Stated expiry ≠ purchase date + duration (±1 day) | `warranty_period_inconsistent` | medium |
| Events out of order (defect/complaint before purchase, response before complaint) | `inconsistent_event_dates` | medium |
| Defect/complaint date vs documented warranty | `coverage_assessment` | info / medium (always "not legal advice") |
| Missing evidence category | `missing_evidence` | medium/low |

Known limits: dd/mm/yyyy dates with both parts ≤ 12 are flagged ambiguous (confidence 0.6). Extraction rules target English invoices and letters with common Indian formats (₹/Rs/INR, Indian digit grouping); other layouts fall back to manual correction or Gemini.

## Provider interfaces (providers/base.py)

`AIProvider`, `OCRProvider`, `StorageProvider` are `Protocol`s. `providers/__init__.py` is the only place that picks an implementation, so a sponsor API can be added by writing one class and one `if` there.

## Persistence

`db/store.py` defines `Repository` (the only thing services/routes use) and `JsonRepository` (local file, zero setup). `database/schema.sql` mirrors the same entities for Supabase with RLS. The production step is a `SupabaseRepository` implementing the same methods (see ROADMAP).

## Security notes

* Auth: Supabase JWT (HS256, audience `authenticated`) verified server-side when `SUPABASE_JWT_SECRET` is set; otherwise demo mode (blocked when `ALLOW_DEMO_MODE=false`).
* Every repository read checks `user_id`; other users get 404, not 403.
* Uploads: extension allow-list, magic-byte check, size cap, filename sanitising, storage-key traversal guard; files only served through authenticated routes with `nosniff`.
* Errors never leak stack traces; security headers on all responses.
* Secrets only in `backend/.env`. The frontend only sees `NEXT_PUBLIC_*` values.
* Redaction is regex best-effort (emails, phones, 16-digit cards, Aadhaar-style, PAN, payment references): review before sharing.
