"use client";

import { Download, ShieldAlert } from "lucide-react";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useCase } from "@/components/case-context";
import { NotAnalyzed } from "@/components/not-analyzed";
import { StatusBadge } from "@/components/fact-table";
import { Badge, Button, Card, CardBody, ErrorBanner, Spinner } from "@/components/ui/primitives";
import { api, downloadBlob } from "@/lib/api";
import type { FactStatus, ReportModel } from "@/lib/types";
import { cn } from "@/lib/utils";

const SEV_TONE = { high: "danger", medium: "warn", low: "neutral", info: "verified" } as const;

export default function ReportPage() {
  const { id } = useParams<{ id: string }>();
  const { hasAnalysis, caseRow, refresh } = useCase();
  const [redact, setRedact] = useState(false);
  const [model, setModel] = useState<ReportModel | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    try { setModel(await api.report(id, "en", redact)); setError(""); } catch (e) { setError(e instanceof Error ? e.message : "Could not build the report"); }
  }, [id, redact]);

  useEffect(() => { if (hasAnalysis) void load(); }, [hasAnalysis, load, caseRow?.last_analyzed_at]);

  async function download() {
    setBusy(true);
    try {
      const b = await api.reportPdf(id, "en", redact);
      downloadBlob(b, `ClaimKit-Report-${(caseRow?.title ?? "case").replace(/[^A-Za-z0-9]+/g, "-")}.pdf`);
      await refresh();
    } catch (e) { setError(e instanceof Error ? e.message : "Download failed"); } finally { setBusy(false); }
  }

  if (!hasAnalysis) return <NotAnalyzed />;
  return (
    <div className="space-y-5">
      <Card>
        <CardBody className="flex flex-wrap items-center gap-4">
          <label className="flex cursor-pointer items-center gap-2 text-sm text-navy-900"><input type="checkbox" checked={redact} onChange={(e) => setRedact(e.target.checked)} className="h-4 w-4 rounded border-slate-300" /> Redact personal information (emails, phones, card numbers)</label>
          <Button onClick={download} loading={busy} className="ml-auto"><Download className="h-4 w-4" /> Download PDF</Button>
        </CardBody>
      </Card>
      {error && <ErrorBanner message={error} />}
      {!model && !error && <Spinner label="Building report…" />}
      {model && (
        <article className="mx-auto max-w-4xl space-y-4 rounded-xl border border-slate-200 bg-white p-6 shadow-card sm:p-10" aria-label="Report preview">
          <header className="border-b-2 border-navy-900 pb-4">
            <p className="text-xs font-bold text-verified">ClaimKit AI</p>
            <h2 className="text-3xl font-bold text-navy-900">Evidence Report</h2>
            <p className="text-slate-600">{model.case.title}</p>
            <p className="text-xs text-slate-400">Generated {model.generated_at.replace("T", " ").slice(0, 16)} UTC{model.redacted && " · personal information redacted (best effort)"}</p>
          </header>

          <Section n={1} title="Case summary">
            <p className="text-sm leading-6 text-slate-800">{model.summary.en}</p>
          </Section>

          <Section n={2} title="Product and purchase">
            <dl className="grid gap-x-6 gap-y-2 text-sm sm:grid-cols-2">
              {([["Product", model.product.name], ["Seller", model.product.seller], ["Purchase date", model.purchase.date], ["Amount", model.purchase.amount],
                ["Warranty duration", model.purchase.warranty_duration_months ? `${model.purchase.warranty_duration_months} months` : null], ["Warranty valid until (per records)", model.purchase.warranty_expiry_per_records]] as const).map(([k, v]) => (
                <div key={k} className="flex justify-between gap-3 border-b border-slate-100 py-1"><dt className="text-slate-500">{k}</dt><dd className="font-medium text-navy-900">{v ?? "Not found"}</dd></div>
              ))}
            </dl>
          </Section>

          <Section n={3} title="Chronological timeline">
            {model.timeline.length ? <ul className="space-y-1.5 text-sm">{model.timeline.map((e, i) => (
              <li key={i} className="flex flex-wrap gap-x-3"><b className="w-40 shrink-0 text-navy-900">{e.date}</b><span className={cn(e.disputed && "font-semibold text-danger")}>{e.title}{e.disputed && " (DISPUTED)"}</span><span className="text-xs text-slate-500">{e.sources.join("; ")}</span></li>
            ))}</ul> : <p className="text-sm text-slate-500">No dated events.</p>}
          </Section>

          <Section n={4} title="Extracted evidence">
            <div className="overflow-x-auto"><table className="w-full min-w-[560px] text-left text-sm"><thead className="bg-navy-900 text-xs text-white"><tr><th className="px-3 py-2">Field</th><th className="px-3 py-2">Value</th><th className="px-3 py-2">Source</th><th className="px-3 py-2">Status</th></tr></thead>
              <tbody>{model.evidence.map((e) => <tr key={e.fact_id} className="border-b border-slate-100"><td className="px-3 py-1.5">{e.field.replace(/_/g, " ")}</td><td className="px-3 py-1.5">{e.value}</td><td className="px-3 py-1.5 text-xs text-slate-500">{e.document} p.{e.page}</td><td className="px-3 py-1.5"><StatusBadge status={e.status as FactStatus} /></td></tr>)}</tbody></table></div>
          </Section>

          <Section n={5} title="Detected contradictions and observations">
            {model.findings.filter((f) => f.type !== "missing_evidence").length === 0 && <p className="text-sm text-slate-500">No contradictions detected.</p>}
            <div className="space-y-3">{model.findings.filter((f) => f.type !== "missing_evidence").map((f) => (
              <div key={f.id} className="rounded-lg border border-slate-200 p-3"><div className="flex flex-wrap items-center gap-2"><Badge tone={SEV_TONE[f.severity]}>{f.severity.toUpperCase()}</Badge><b className="text-navy-900">{f.title}</b></div>
                <p className="mt-1 text-sm text-slate-700">{f.explanation}</p>
                {f.evidence.map((e) => <p key={e.fact_id} className="mt-1 border-l-2 border-slate-300 pl-2 text-xs text-slate-600">“{e.text}” · {e.document}, page {e.page}</p>)}</div>
            ))}</div>
          </Section>

          <Section n={6} title="Missing evidence and completeness">
            <p className="mb-2 text-sm font-semibold text-navy-900">Score: {model.gaps.score} / 100</p>
            <ul className="space-y-1 text-sm">{model.gaps.items.map((i) => <li key={i.key} className="flex justify-between border-b border-slate-100 py-1"><span>{i.label}</span><Badge tone={i.status === "found" ? "verified" : "warn"}>{i.status === "found" ? "Found" : "Missing"}</Badge></li>)}</ul>
            <p className="mt-2 text-xs text-slate-500">{model.gaps.disclaimer}</p>
          </Section>

          <Section n={7} title="Original source references">
            <ul className="space-y-1 text-xs">{model.documents.map((d) => <li key={d.id}><b className="text-navy-900">{d.filename}</b> <span className="text-slate-500">({d.type.replace(/_/g, " ")})</span><br /><span className="font-mono text-[11px] text-slate-500 break-all">SHA-256 {d.sha256}</span></li>)}</ul>
          </Section>

          <Section n={8} title="Suggested next steps (AI-generated suggestions)">
            <ol className="list-decimal space-y-1 pl-5 text-sm text-slate-800">{model.next_steps.map((s, i) => <li key={i}>{s}</li>)}</ol>
          </Section>

          <footer className="flex items-start gap-2 border-t border-slate-200 pt-4 text-xs text-slate-500"><ShieldAlert className="mt-0.5 h-4 w-4 shrink-0" aria-hidden /> {model.disclaimer}</footer>
        </article>
      )}
    </div>
  );
}

function Section({ n, title, children }: { n: number; title: string; children: React.ReactNode }) {
  return (
    <section>
      <h3 className="mb-2 mt-2 text-lg font-bold text-navy-900">{n}. {title}</h3>
      {children}
    </section>
  );
}

