"use client";

import { Eye, FileImage, FileText, Trash2 } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Textarea } from "@/components/ui/primitives";
import { useCase } from "@/components/case-context";
import { api } from "@/lib/api";
import { DOC_TYPE_LABELS, type Doc, type DocType } from "@/lib/types";
import { fmtBytes } from "@/lib/utils";

const STATUS = {
  uploaded: { tone: "neutral", label: "Uploaded" },
  processing: { tone: "info", label: "Processing" },
  processed: { tone: "verified", label: "Text extracted" },
  needs_text: { tone: "warn", label: "Needs text" },
  failed: { tone: "danger", label: "Failed" },
} as const;

function ManualText({ doc, onDone }: { doc: Doc; onDone: () => void }) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState("");
  async function save() {
    setBusy(true);
    try { await api.setDocumentText(doc.id, [text]); onDone(); } catch (e) { setErr(e instanceof Error ? e.message : "Failed"); setBusy(false); }
  }
  return (
    <div className="mt-3 space-y-2 rounded-lg border border-warn/30 bg-warn-soft p-3">
      <p className="text-sm text-warn">{doc.status_detail || "No readable text."} Type or paste the document text below (copy it exactly as written) to include this document in the analysis.</p>
      <Textarea value={text} onChange={(e) => setText(e.target.value)} placeholder="Paste the text of this document…" aria-label={`Text of ${doc.filename}`} />
      {err && <p className="text-sm text-danger">{err}</p>}
      <Button size="sm" onClick={save} loading={busy} disabled={text.trim().length < 10}>Save text</Button>
    </div>
  );
}

export function DocumentList() {
  const { docs, refresh, openSource } = useCase();
  const [error, setError] = useState("");

  async function changeType(id: string, t: DocType) {
    try { await api.setDocumentType(id, t); await refresh(); } catch (e) { setError(e instanceof Error ? e.message : "Failed"); }
  }
  async function remove(d: Doc) {
    if (!confirm(`Delete "${d.filename}"? Its extracted facts are removed and the case needs re-analysis.`)) return;
    try { await api.deleteDocument(d.id); await refresh(); } catch (e) { setError(e instanceof Error ? e.message : "Failed"); }
  }

  if (!docs.length) return <p className="py-6 text-center text-sm text-slate-500">No documents yet. Upload your invoice, warranty certificate and any seller messages.</p>;

  return (
    <div>
      {error && <p className="px-5 pb-2 text-sm text-danger">{error}</p>}
      <ul className="divide-y divide-slate-100">
        {docs.map((d) => {
          const st = STATUS[d.status];
          const Icon = d.mime_type === "application/pdf" ? FileText : FileImage;
          return (
            <li key={d.id} className="px-5 py-4">
              <div className="flex flex-wrap items-center gap-3">
                <Icon className="h-5 w-5 shrink-0 text-navy-700" aria-hidden />
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium text-navy-900">{d.filename}</p>
                  <p className="text-xs text-slate-500">{fmtBytes(d.size_bytes)} · {d.page_count} page(s) · SHA-256 <span className="font-mono">{d.sha256.slice(0, 10)}…</span></p>
                </div>
                <label className="sr-only" htmlFor={`type-${d.id}`}>Document type</label>
                <select id={`type-${d.id}`} value={d.doc_type} onChange={(e) => changeType(d.id, e.target.value as DocType)} className="h-8 rounded-md border border-slate-300 bg-white px-2 text-xs">
                  {Object.entries(DOC_TYPE_LABELS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
                <Badge tone={st.tone}>{st.label}</Badge>
                {d.status === "processed" && d.classification_confidence > 0 && d.classification_confidence < 1 && <Badge>{Math.round(d.classification_confidence * 100)}% sure of type</Badge>}
                <Button variant="ghost" size="icon" aria-label={`Preview ${d.filename}`} onClick={() => openSource({ documentId: d.id })}><Eye className="h-4 w-4" /></Button>
                <Button variant="ghost" size="icon" aria-label={`Delete ${d.filename}`} onClick={() => remove(d)}><Trash2 className="h-4 w-4 text-slate-500" /></Button>
              </div>
              {d.status === "needs_text" && <ManualText doc={d} onDone={refresh} />}
            </li>
          );
        })}
      </ul>
    </div>
  );
}
