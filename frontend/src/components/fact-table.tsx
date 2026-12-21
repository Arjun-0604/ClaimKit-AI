"use client";

import { Check, Pencil, X } from "lucide-react";
import { useState } from "react";
import { Badge, Button, Input } from "@/components/ui/primitives";
import { useCase } from "@/components/case-context";
import { api } from "@/lib/api";
import type { Fact, FactStatus } from "@/lib/types";
import { fmtDate, titleCase } from "@/lib/utils";

export const STATUS_META: Record<FactStatus, { tone: "verified" | "warn" | "danger" | "neutral" | "info" | "navy"; label: string; help: string }> = {
  verified: { tone: "verified", label: "Verified", help: "Found in a record document (invoice, warranty, payment) and not contradicted." },
  seller_claim: { tone: "warn", label: "Seller claim", help: "A statement by the seller. An assertion, not proof." },
  user_claim: { tone: "info", label: "User claim", help: "Provided by you; not independently verified." },
  unverified: { tone: "neutral", label: "Needs review", help: "Read from a scan/chat or with low confidence. Check it against the original." },
  contradicted: { tone: "danger", label: "Contradicted", help: "Conflicts with another document." },
  user_corrected: { tone: "navy", label: "Corrected by you", help: "You edited this value. The original source quote is kept." },
};

export function StatusBadge({ status }: { status: FactStatus }) {
  const m = STATUS_META[status];
  return <Badge tone={m.tone} title={m.help}>{m.label}</Badge>;
}

export function displayValue(f: Fact): string {
  if (f.normalized_value && f.field.endsWith("_date")) return `${fmtDate(f.normalized_value)}`;
  return f.value;
}

export function FactRow({ f, editable }: { f: Fact; editable?: boolean }) {
  const { docs, openSource, refresh } = useCase();
  const [editing, setEditing] = useState(false);
  const [val, setVal] = useState(f.value);
  const [err, setErr] = useState("");
  const [busy, setBusy] = useState(false);
  const doc = docs.find((d) => d.id === f.document_id);

  async function save() {
    setBusy(true);
    setErr("");
    try { await api.correctFact(f.id, val.trim()); setEditing(false); await refresh(); } catch (e) { setErr(e instanceof Error ? e.message : "Could not save"); } finally { setBusy(false); }
  }

  return (
    <tr className="border-t border-slate-100 align-top">
      <td className="px-4 py-3 text-sm font-medium text-navy-900">{titleCase(f.field)}</td>
      <td className="px-4 py-3 text-sm text-slate-800">
        {editing ? (
          <div className="space-y-1">
            <div className="flex items-center gap-1"><Input value={val} onChange={(e) => setVal(e.target.value)} className="h-8" aria-label={`Corrected ${f.field}`} />
              <Button size="icon" variant="success" onClick={save} loading={busy} aria-label="Save correction"><Check className="h-4 w-4" /></Button>
              <Button size="icon" variant="ghost" onClick={() => { setEditing(false); setVal(f.value); setErr(""); }} aria-label="Cancel"><X className="h-4 w-4" /></Button></div>
            {err && <p className="text-xs text-danger">{err}</p>}
          </div>
        ) : (
          <div className="flex items-start gap-2"><span>{displayValue(f)}</span>
            {f.normalized_value && f.field.endsWith("_date") && displayValue(f) !== f.value && <span className="text-xs text-slate-400">(“{f.value}”)</span>}
            {editable && f.field !== "important_statement" && <button onClick={() => setEditing(true)} aria-label={`Correct ${f.field}`} className="text-slate-400 hover:text-navy-900"><Pencil className="h-3.5 w-3.5" /></button>}
          </div>
        )}
      </td>
      <td className="px-4 py-3 text-sm">
        <button onClick={() => openSource({ documentId: f.document_id, page: f.page, factId: f.id })} className="text-left text-navy-700 hover:underline">
          {doc?.filename ?? "document"} <span className="text-slate-500">p.{f.page}</span>
        </button>
        <p className="mt-0.5 max-w-xs truncate text-xs text-slate-500" title={f.supporting_text}>“{f.supporting_text}”</p>
      </td>
      <td className="px-4 py-3"><StatusBadge status={f.status} /><p className="mt-1 text-xs text-slate-400">{Math.round(f.confidence * 100)}% · {f.extraction_method}</p></td>
    </tr>
  );
}

export function FactTable({ facts, editable }: { facts: Fact[]; editable?: boolean }) {
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-left">
        <thead className="bg-slate-50 text-xs uppercase tracking-wide text-slate-500">
          <tr><th className="px-4 py-2 font-semibold">Field</th><th className="px-4 py-2 font-semibold">Value</th><th className="px-4 py-2 font-semibold">Source (click to open)</th><th className="px-4 py-2 font-semibold">Status</th></tr>
        </thead>
        <tbody>{facts.map((f) => <FactRow key={f.id} f={f} editable={editable} />)}</tbody>
      </table>
    </div>
  );
}
