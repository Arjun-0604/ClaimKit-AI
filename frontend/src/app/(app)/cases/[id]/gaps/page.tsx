"use client";

import { CheckCircle2, Circle, Info } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCase } from "@/components/case-context";
import { Badge, Card, CardBody, CardHeader, CardTitle, Spinner } from "@/components/ui/primitives";
import { cn } from "@/lib/utils";

function ScoreRing({ score }: { score: number }) {
  const r = 52;
  const c = 2 * Math.PI * r;
  const tone = score >= 80 ? "#15803D" : score >= 50 ? "#C2410C" : "#B91C1C";
  return (
    <svg viewBox="0 0 120 120" className="h-36 w-36" role="img" aria-label={`Documentation completeness ${score} out of 100`}>
      <circle cx="60" cy="60" r={r} fill="none" stroke="#E2E8F0" strokeWidth="10" />
      <circle cx="60" cy="60" r={r} fill="none" stroke={tone} strokeWidth="10" strokeLinecap="round" strokeDasharray={`${(score / 100) * c} ${c}`} transform="rotate(-90 60 60)" />
      <text x="60" y="58" textAnchor="middle" className="fill-navy-900 text-3xl font-bold" style={{ fontSize: 30, fontWeight: 700 }}>{score}</text>
      <text x="60" y="76" textAnchor="middle" style={{ fontSize: 10, fill: "#64748B" }}>out of 100</text>
    </svg>
  );
}

export default function GapsPage() {
  const { id } = useParams<{ id: string }>();
  const { gaps, docs } = useCase();
  if (!gaps) return <Spinner />;
  const name = (docId: string) => docs.find((d) => d.id === docId)?.filename ?? "document";
  return (
    <div className="grid gap-5 lg:grid-cols-3">
      <Card className="lg:col-span-1">
        <CardHeader><CardTitle>Documentation completeness</CardTitle></CardHeader>
        <CardBody className="flex flex-col items-center gap-3 text-center">
          <ScoreRing score={gaps.score} />
          <p className="flex items-start gap-2 rounded-lg bg-amber-50 px-3 py-2 text-left text-xs text-amber-900"><Info className="mt-0.5 h-4 w-4 shrink-0" aria-hidden /> {gaps.disclaimer}</p>
          <details className="w-full text-left text-xs text-slate-600"><summary className="cursor-pointer font-medium text-navy-900">How is this score calculated?</summary><p className="mt-2 leading-5">{gaps.formula}</p></details>
        </CardBody>
      </Card>
      <Card className="lg:col-span-2">
        <CardHeader><CardTitle>Evidence checklist</CardTitle></CardHeader>
        <ul className="divide-y divide-slate-100">
          {gaps.items.map((it) => (
            <li key={it.key} className="flex items-start gap-3 px-5 py-4">
              {it.status === "found" ? <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-verified" aria-label="Found" /> : <Circle className="mt-0.5 h-5 w-5 shrink-0 text-warn" aria-label="Missing" />}
              <div className="min-w-0 flex-1">
                <div className="flex flex-wrap items-center gap-2"><p className="font-medium text-navy-900">{it.label}</p><Badge tone={it.status === "found" ? "verified" : "warn"}>{it.status === "found" ? "Found" : "Missing"}</Badge><span className="text-xs text-slate-400">weight {it.weight}</span></div>
                {it.status === "found" ? (
                  it.page_refs && it.page_refs.length > 0 ? (
                    <div className="mt-1 space-y-1 text-sm text-slate-500">
                      {it.page_refs.map((pr, idx) => (
                        <p key={`${pr.document_id}-${pr.page}-${idx}`}>
                          <span className="font-medium text-slate-700">{pr.filename}</span> · page {pr.page}
                          {pr.quote ? <span className="ml-1 text-xs text-slate-400">(“{pr.quote}”)</span> : null}
                        </p>
                      ))}
                    </div>
                  ) : (
                    <p className="text-sm text-slate-500">{it.document_ids.map(name).join(", ")}</p>
                  )
                ) : (
                  <p className={cn("text-sm text-slate-600")}>{it.suggestion}</p>
                )}
              </div>
            </li>
          ))}
        </ul>
        <CardBody className="border-t border-slate-100 text-sm text-slate-500">Added a document? <Link href={`/cases/${id}`} className="font-medium text-navy-900 underline">Upload it here</Link> and re-run the analysis.</CardBody>
      </Card>
    </div>
  );
}
