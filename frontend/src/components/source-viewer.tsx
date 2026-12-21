"use client";

import { ExternalLink, FileText, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { Badge, Button, Spinner } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import type { Doc, Fact } from "@/lib/types";
import { cn, titleCase } from "@/lib/utils";

export interface SourceTarget {
  documentId: string;
  page?: number;
  factId?: string;
  /** Fallback highlight when the fact is not in the loaded ledger. */
  quote?: string;
}

/** Side panel showing the extracted text with the supporting evidence highlighted, plus the untouched original file. */
export function SourceViewer({ target, facts, onClose }: { target: SourceTarget; facts: Fact[]; onClose: () => void }) {
  const [doc, setDoc] = useState<Doc | null>(null);
  const [pages, setPages] = useState<string[]>([]);
  const [docFacts, setDocFacts] = useState<Fact[]>([]);
  const [error, setError] = useState("");
  const [tab, setTab] = useState<"text" | "original">("text");
  const [page, setPage] = useState(target.page ?? 1);
  const [fileUrl, setFileUrl] = useState<string | null>(null);
  const markRef = useRef<HTMLElement | null>(null);

  useEffect(() => {
    let cancelled = false;
    api.documentText(target.documentId).then((r) => {
      if (cancelled) return;
      setDoc(r.document);
      setPages(r.pages);
      setDocFacts(r.facts);
    }).catch((e) => !cancelled && setError(e instanceof Error ? e.message : "Could not load the document"));
    return () => { cancelled = true; };
  }, [target.documentId]);

  useEffect(() => {
    if (tab !== "original" || fileUrl) return;
    let url: string | null = null;
    api.documentFile(target.documentId).then((b) => { url = URL.createObjectURL(b); setFileUrl(url); }).catch((e) => setError(e instanceof Error ? e.message : "Could not load the file"));
    return () => { /* revoked on unmount below */ };
  }, [tab, fileUrl, target.documentId]);
  useEffect(() => () => { if (fileUrl) URL.revokeObjectURL(fileUrl); }, [fileUrl]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  const activeFact = useMemo(() => facts.find((f) => f.id === target.factId) ?? docFacts.find((f) => f.id === target.factId), [facts, docFacts, target.factId]);
  const text = pages[page - 1] ?? "";

  const segments = useMemo(() => {
    let start = activeFact && activeFact.page === page ? activeFact.char_start : null;
    let end = activeFact && activeFact.page === page ? activeFact.char_end : null;
    if ((start == null || end == null) && target.quote) {
      const idx = text.toLowerCase().indexOf(target.quote.toLowerCase().slice(0, 60));
      if (idx >= 0) { start = idx; end = idx + Math.min(target.quote.length, text.length - idx); }
    }
    if (start == null || end == null || start >= text.length) return [{ t: text, hl: false }];
    return [{ t: text.slice(0, start), hl: false }, { t: text.slice(start, end), hl: true }, { t: text.slice(end), hl: false }];
  }, [activeFact, page, text, target.quote]);

  useEffect(() => { markRef.current?.scrollIntoView({ block: "center", behavior: "smooth" }); }, [segments, tab]);

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-navy-950/50" role="dialog" aria-modal="true" aria-label="Source document" onClick={onClose}>
      <div className="flex h-full w-full max-w-2xl flex-col bg-white shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-start justify-between gap-3 border-b border-slate-200 px-5 py-4">
          <div className="min-w-0">
            <p className="flex items-center gap-2 truncate font-semibold text-navy-900"><FileText className="h-4 w-4 shrink-0" aria-hidden /> {doc?.filename ?? "Loading…"}</p>
            {doc && <p className="mt-1 flex flex-wrap items-center gap-2 text-xs text-slate-500"><Badge>{titleCase(doc.doc_type)}</Badge> <span>Text from {doc.text_source.replace("_", " ")}</span> <span className="font-mono">sha256 {doc.sha256.slice(0, 12)}…</span></p>}
          </div>
          <button onClick={onClose} aria-label="Close source viewer" className="rounded-md p-1 text-slate-500 hover:bg-slate-100"><X className="h-5 w-5" /></button>
        </div>
        <div className="flex items-center gap-2 border-b border-slate-100 px-5 py-2 text-sm">
          <button className={cn("rounded-md px-3 py-1.5 font-medium", tab === "text" ? "bg-navy-900 text-white" : "text-slate-600 hover:bg-slate-100")} onClick={() => setTab("text")}>Evidence text</button>
          <button className={cn("rounded-md px-3 py-1.5 font-medium", tab === "original" ? "bg-navy-900 text-white" : "text-slate-600 hover:bg-slate-100")} onClick={() => setTab("original")}>Original file</button>
          {tab === "text" && pages.length > 1 && (
            <div className="ml-auto flex items-center gap-1">
              {pages.map((_, i) => <button key={i} onClick={() => setPage(i + 1)} className={cn("h-7 w-7 rounded-md text-xs font-medium", page === i + 1 ? "bg-navy-900 text-white" : "bg-slate-100 text-slate-600")}>{i + 1}</button>)}
            </div>
          )}
          {tab === "original" && fileUrl && <a href={fileUrl} target="_blank" rel="noreferrer" className="ml-auto inline-flex items-center gap-1 text-xs text-slate-600 hover:underline"><ExternalLink className="h-3 w-3" /> Open in new tab</a>}
        </div>
        <div className="min-h-0 flex-1 overflow-auto bg-slate-50 p-5">
          {error && <p className="text-sm text-danger">{error}</p>}
          {!error && !doc && <Spinner />}
          {tab === "text" && doc && (
            <>
              {activeFact && <p className="mb-3 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-900">Highlighted: <b>{titleCase(activeFact.field)}</b> = “{activeFact.value}” (page {activeFact.page}, {activeFact.status.replace("_", " ")})</p>}
              <pre className="whitespace-pre-wrap break-words rounded-lg border border-slate-200 bg-white p-4 font-mono text-[13px] leading-6 text-slate-800">
                {segments.map((s, i) => s.hl ? <mark key={i} ref={(el) => { markRef.current = el; }} className="source-highlight">{s.t}</mark> : <span key={i}>{s.t}</span>)}
              </pre>
              {!text && <p className="text-sm text-slate-500">No text on this page.</p>}
            </>
          )}
          {tab === "original" && doc && (!fileUrl ? <Spinner label="Loading original…" /> : doc.mime_type === "application/pdf"
            ? <iframe title={doc.filename} src={fileUrl} className="h-full min-h-[70vh] w-full rounded-lg border border-slate-200 bg-white" />
            // eslint-disable-next-line @next/next/no-img-element
            : <img src={fileUrl} alt={doc.filename} className="mx-auto max-h-full rounded-lg border border-slate-200 bg-white" />)}
        </div>
        <div className="border-t border-slate-200 px-5 py-3 text-right"><Button variant="outline" size="sm" onClick={onClose}>Close</Button></div>
      </div>
    </div>
  );
}
