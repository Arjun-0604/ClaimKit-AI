# Team Brain Bytes — Aether'27 Winning Demo Script (30 Seconds)

## One-Line Hook
> "ChatGPT summarizes documents and guesses. **ClaimKit AI** verifies consumer disputes with exact, source-linked citations."

---

## 30-Second Live Walkthrough

| Time | What You Do | What You Say |
|---|---|---|
| **0–5s** | On Dashboard, click **`1-Click NovaBook X14 Demo`**. | "Consumers lose valid warranty disputes because proof is scattered across PDFs, receipts, and seller emails. Watch what happens in one click." |
| **5–13s** | Point at the **Trust Strip** (`X/Y facts grounded · 0 unverified quotes`) and the **Executive Summary card**. | "Every single fact is verified against the original document before it enters our ledger—zero unverified quotes." |
| **13–22s** | Point at the high-severity **Contradiction Card**, then click one evidence chip to open `SourceViewer`. | "Here our engine caught the seller claiming the warranty expired in 2026 while the certificate proves it's valid until 2027—and clicking opens the exact highlighted line in the original PDF." |
| **22–30s** | Switch briefly to **Timeline** and **Evidence gaps**, then end on the **Export PDF** button. | "It builds the chronological timeline, flags missing proof with a readiness score, and exports a clean, source-linked Evidence Report." |

### Bonus 15-Second Proof (If Judges Ask "Is This Hardcoded?")
Upload one **real messy phone photo of a receipt** into a new case. Our Pillow preprocessor (`exif_transpose`, `autocontrast`, `UnsharpMask`) cleans it up, Gemini Vision transcribes it (Tesseract fallback offline), and the grounding gate verifies every extracted quote.

---

## Likely Judge Questions (Sharp Answers)
- **How do you prevent hallucinations?**
  Every LLM output is treated as untrusted. `validation.py` checks that `supporting_text` literally exists inside the document text and stores `char_start`/`char_end`. In `summarize_case()`, any `cited_fact_id` not in the verified ledger is automatically dropped and counted.
- **What happens if OCR misreads a blurry photo?**
  We run EXIF rotation + autocontrast + sharpening in `ocr_tesseract.py`, route to Gemini 2.0 Flash Vision first, and fall back to Tesseract. Low-confidence or OCR-derived facts are flagged `unverified` for human review rather than treated as proven.
- **What if venue Wi-Fi or Gemini rate-limits?**
  Flip `backend/.env.demo` into `backend/.env` (`AI_PROVIDER=rules`, `STORAGE_PROVIDER=local`, `ALLOW_DEMO_MODE=true`). The full pipeline—extraction, contradiction detection, timeline, gap score, and source highlighting—runs 100% offline.

---

## Deployment Checklist (When on Fast Wi-Fi)
1. **Verify locally first:** run `pytest -v` in `claimkit-ai/backend` and `npm.cmd run build` in `claimkit-ai/frontend`.
2. **Backend (Render):** connect repo, apply `claimkit-ai/render.yaml`, and fill in `GEMINI_API_KEY`, `SUPABASE_URL`, `SUPABASE_SERVICE_KEY`, `SUPABASE_JWT_SECRET`, and `CORS_ORIGINS`.
3. **Frontend (Vercel):** import repo with Root Directory `claimkit-ai/frontend`, set `NEXT_PUBLIC_API_URL`, `NEXT_PUBLIC_SUPABASE_URL`, and `NEXT_PUBLIC_SUPABASE_ANON_KEY`.
4. **Update `CORS_ORIGINS`** on Render to your exact Vercel URL (`https://<app>.vercel.app`).
5. **Confirm `/api/health`** returns `status: "ok"`, `ai_available: true`.
