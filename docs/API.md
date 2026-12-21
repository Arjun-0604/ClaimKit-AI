# API reference

Base URL `http://localhost:8000`. Interactive docs: `/docs`. With `SUPABASE_JWT_SECRET` set, send `Authorization: Bearer <supabase access token>` on every call except `/api/health`.

| Method & path | Purpose |
|---|---|
| `GET /api/health` | Auth mode, AI/OCR availability, Tamil font, upload limit |
| `GET /api/me` | Current user |
| `GET /api/dashboard` | Totals, recent cases, status breakdown |
| `POST /api/cases` | Create case `{title, product_name?, seller_name?, description?}` |
| `GET /api/cases` | List the user's cases with counts and score |
| `GET /api/cases/{id}` | Case + documents |
| `DELETE /api/cases/{id}` | Delete case, facts, findings and stored files |
| `POST /api/cases/{id}/documents` | Multipart `files[]`. Returns `{documents, rejected[{filename, reason}]}` |
| `GET /api/cases/{id}/documents` | List documents |
| `GET /api/documents/{id}/file` | Original file (authenticated) |
| `GET /api/documents/{id}/text` | Extracted text per page + that document's facts |
| `PUT /api/documents/{id}/text` | Manual transcription `{pages[], doc_type?}` for scans without OCR |
| `PATCH /api/documents/{id}/type?doc_type=` | Override classification |
| `DELETE /api/documents/{id}` | Delete file + its facts; clears stale analysis |
| `POST /api/cases/{id}/analyze` | Extract facts, verify, build timeline + gaps. Returns counts + warnings |
| `GET /api/cases/{id}/facts` | Evidence ledger |
| `PATCH /api/facts/{id}` | Manual correction `{value}`; re-runs verification |
| `GET /api/cases/{id}/findings` | Contradictions, observations, missing evidence (each with `evidence[]`: document, page, quoted text) |
| `GET /api/cases/{id}/timeline` | Ordered events with sources |
| `GET /api/cases/{id}/gaps` | Checklist, score, formula, disclaimer |
| `GET /api/cases/{id}/report?lang=en\|ta\|both&redact=bool` | Report JSON (preview) |
| `GET /api/cases/{id}/report.pdf?lang=&redact=` | PDF download |
| `POST /api/demo/load` | Create the fictional NovaBook X14 case from `sample_documents/demo_case` and analyze it |

Errors: `400` bad request · `401` auth · `404` not found (also for other users' data) · `409` report before analysis · `413` file too large · `415` bad file type/content · `422` validation.

## Example

```bash
curl -X POST localhost:8000/api/demo/load           # -> {"case_id": "case_ab12..."}
curl localhost:8000/api/cases/case_ab12.../findings
curl -o report.pdf "localhost:8000/api/cases/case_ab12.../report.pdf?lang=both"
```
