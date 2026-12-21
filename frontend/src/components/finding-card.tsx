"use client";

import { AlertOctagon, AlertTriangle, ChevronRight, Info, ShieldCheck } from "lucide-react";
import { Badge, Card } from "@/components/ui/primitives";
import { useCase } from "@/components/case-context";
import type { Finding } from "@/lib/types";
import { cn } from "@/lib/utils";

const SEV = {
  high: { tone: "danger", icon: AlertOctagon, border: "border-l-danger", label: "High" },
  medium: { tone: "warn", icon: AlertTriangle, border: "border-l-warn", label: "Medium" },
  low: { tone: "neutral", icon: Info, border: "border-l-slate-400", label: "Low" },
  info: { tone: "verified", icon: ShieldCheck, border: "border-l-verified", label: "Observation" },
} as const;

export function FindingCard({ f }: { f: Finding }) {
  const { openSource } = useCase();
  const s = SEV[f.severity];
  const Icon = s.icon;
  return (
    <Card className={cn("border-l-4 p-5", s.border)}>
      <div className="flex flex-wrap items-center gap-2">
        <Icon className={cn("h-5 w-5", f.severity === "high" ? "text-danger" : f.severity === "medium" ? "text-warn" : f.severity === "info" ? "text-verified" : "text-slate-500")} aria-hidden />
        <h3 className="font-semibold text-navy-900">{f.title}</h3>
        <Badge tone={s.tone}>{s.label}</Badge>
        {f.verification_status === "rule_verified" && f.evidence.length > 0 && <Badge tone="navy">Rule verified</Badge>}
      </div>
      <p className="mt-2 text-sm leading-6 text-slate-700">{f.explanation}</p>
      {f.evidence.length > 0 && (
        <div className="mt-4 space-y-2">
          <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Supporting evidence</p>
          {f.evidence.map((e) => (
            <button key={e.fact_id} onClick={() => openSource({ documentId: e.document_id, page: e.page, factId: e.fact_id, quote: e.text })} className="group flex w-full items-start gap-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-left transition-colors hover:border-navy-700 hover:bg-white">
              <div className="min-w-0 flex-1">
                <p className="text-sm text-slate-800">“{e.text}”</p>
                <p className="mt-1 text-xs text-slate-500">{e.document_name} · page {e.page} · {e.field.replace(/_/g, " ")}: <b>{e.value}</b></p>
              </div>
              <span className="flex shrink-0 items-center gap-1 text-xs font-medium text-navy-700 group-hover:underline">Open source <ChevronRight className="h-3.5 w-3.5" aria-hidden /></span>
            </button>
          ))}
        </div>
      )}
    </Card>
  );
}
