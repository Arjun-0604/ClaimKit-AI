# ClaimKit AI - Every Claim Needs Evidence

Evidence intelligence for consumer disputes (Aether'27 · Team Brain Bytes).
Upload an invoice, warranty certificate, payment proof and the seller's replies. ClaimKit AI extracts the facts, cross-checks them with **deterministic Python rules**, builds a timeline, lists missing evidence and produces a **source-linked PDF evidence report**. Every finding quotes the original text, document and page.

> ClaimKit AI organises documents you provide. It is **not legal advice**. The completeness score is **not** a probability of winning. A SHA-256 hash shows a file is unchanged since upload; it does **not** prove the document is authentic. All demo documents are fictional.

---

## 1. What works today (honest status)

| Area | Status |
|---|---|
| Upload (PDF/JPG/PNG), drag-and-drop, progress, type + size + magic-byte validation, SHA-256, preview, delete | **Fully implemented, tested** |
| PDF text extraction (PyMuPDF) | **Fully implemented, tested** |
| OCR for scans/images (Tesseract) | **Implemented.** Tested on a clean rendered image only, not on noisy phone photos. Needs the Tesseract program installed |
| Document classification (transparent keyword scoring, user can override) | **Fully implemented, tested** |
| Rule-based fact extraction with source quote, page, character span, validation, "never invent" grounding | **Fully implemented, tested** |
| Manual correction of any fact (re-runs verification) and manual text entry for unreadable scans | **Fully implemented, tested** |
| Verification engine (purchase date, warranty expiry, amount, date-order, duration-vs-expiry, seller-vs-record) | **Fully implemented, tested, incl. false-positive tests** |
| Timeline with disputed/uncertain markers and per-event sources | **Fully implemented, tested** |
| Evidence gap checklist + 0-100 completeness score with formula | **Fully implemented, tested** |
| PDF report (9 sections), on-screen preview, clear English summary, PII redaction | **Fully implemented, tested** |
| Local-user data isolation, JWT verification, private file storage, security headers | **Implemented, tested** |
| Frontend (13 pages, responsive) | **Implemented.** Built and clicked through in a real browser (demo flow, no console errors) |
| **Gemini extraction/vision** | **Needs your API key. Not tested here** (no key available). Gemini output is untrusted: facts whose quote isn't literally in the document are rejected (unit-tested with a fake LLM) |
| **Supabase sign-in (frontend) + token check (backend)** | **Needs your Supabase project.** Backend token verification is tested with forged/expired/wrong-audience tokens. The sign-in screens have not been run against a real Supabase project |
| **Supabase database + storage** | **Storage wired; database not wired yet.** `SupabaseStorage` (`backend/app/providers/storage_supabase.py`) is implemented and activates when `STORAGE_PROVIDER=supabase`, `SUPABASE_URL`, and `SUPABASE_SERVICE_KEY` are configured; otherwise the app uses local JSON + local folder. `database/schema.sql` (tables + RLS + private bucket) is ready but **has not been run against a real Supabase project** |
| Vercel / Render deployment | **Not done.** Instructions below, untested |
| Demo mode (no keys) | Works out of the box: one shared local user. Do not put real documents in it |

## 2. Run it on Windows (PowerShell)

Prerequisites: Python 3.11+, Node.js 20+.

**Backend** (terminal 1)
```powershell
cd claimkit-ai\backend
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8000
```
If PowerShell blocks the activate script: `Set-ExecutionPolicy -Scope Process Bypass`.

**Frontend** (terminal 2)
```powershell
cd claimkit-ai\frontend
npm install
copy .env.example .env.local
npm run dev
```
Open http://localhost:3000 → **Open app** → **Load demo case**. The API docs are at http://localhost:8000/docs.

**Optional: OCR for scans** - install Tesseract (`winget install UB-Mannheim.TesseractOCR`), then add `C:\Program Files\Tesseract-OCR` to PATH and restart the backend. Check Settings in the app: "OCR" should turn green.

**Optional: Gemini** - in `backend\.env` set `AI_PROVIDER=gemini` and `GEMINI_API_KEY=...` (key from https://aistudio.google.com). Keys live only in `backend\.env`, never in the frontend.

**Run the tests**
```powershell
cd claimkit-ai\backend
pip install -r requirements-dev.txt
python -m pytest -q        # 44 tests
cd ..\frontend
npm run typecheck
```

macOS/Linux: same steps with `python3 -m venv .venv && source .venv/bin/activate` and `cp`.

## 3. The 60-second demo (the scripted fictional case)

1. Dashboard → **Load demo case** (runs the real pipeline on three synthetic PDFs in `sample_documents/demo_case/`).
2. **Contradictions** tab → the red finding: seller says the warranty expired **31 Oct 2026**, the invoice and warranty certificate say **9 May 2027** (190 days apart).
3. Click **Open source** → the exact sentence is highlighted in the original text; switch to **Original file** to see the PDF.
4. **Timeline** → the disputed event; **Evidence gaps** → score 55/100 with what's missing; **Report** → review the English summary, tick redaction, **Download PDF**.
5. To show it's not canned: on the Documents tab upload your own files, e.g. `sample_documents/consistent_case/` (no contradictions) or edit a date and re-run.

Backup if the live demo fails: the "Load demo case" button needs no network and no API key.

## 4. Tamil font

PDF reports embed the Tamil summary as an image rendered by PyMuPDF/HarfBuzz (ReportLab cannot shape Tamil correctly). It uses the bundled `backend/assets/fonts/FreeSerif.ttf` (GNU FreeFont, GPL with font exception). To use Noto Sans Tamil, download the `.ttf` and set `TAMIL_FONT_PATH` in `backend/.env`. The in-app preview always shows Tamil.

## 5. Deploying (untested - written from the docs)

* **Frontend → Vercel**: import the repo, root directory `frontend`, set `NEXT_PUBLIC_API_URL` to the backend URL (+ the two Supabase variables if using sign-in).
* **Backend → Render**: root directory `backend`, build `pip install -r requirements.txt`, start `uvicorn app.main:app --host 0.0.0.0 --port $PORT`. Set `CORS_ORIGINS` to the Vercel URL, `ALLOW_DEMO_MODE=false`, `SUPABASE_JWT_SECRET`, and (optionally) `GEMINI_API_KEY`. Render's free disk is ephemeral, so uploads and the JSON store reset on redeploy until `SupabaseRepository` + Supabase Storage are implemented. Tesseract needs a Docker image or a build step on Render.
* **Supabase**: create a project, run `database/schema.sql` in the SQL editor, copy the URL, anon key (frontend) and JWT secret (backend).

## 6. Project layout

```
backend/app/
  api/routes.py            REST endpoints (thin)
  core/                    config (.env), auth + upload security
  db/store.py              Repository interface + local JSON implementation
  models/schemas.py        Pydantic models (Fact = evidence-ledger row)
  providers/               AI (Gemini / rules), OCR (Tesseract), storage (local) interfaces
  services/                pdf_extraction, classification, extraction, validation,
                           ledger, contradictions, timeline, gaps, report, redaction, pipeline
backend/tests/             44 tests (engine accuracy, false positives, API, security, competition readiness)
frontend/src/app/          Next.js pages (landing, auth, dashboard, case workspace tabs, settings)
frontend/src/components/   UI primitives, source viewer, finding cards, fact table, upload
database/schema.sql        Supabase schema + RLS + private bucket
sample_documents/          Fictional demo + consistent cases (regenerate: python scripts/generate_sample_documents.py)
docs/                      ARCHITECTURE.md, API.md, ROADMAP.md
```

See `docs/ARCHITECTURE.md` for how a fact flows from a PDF to a finding.
