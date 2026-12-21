"use client";

import { useMemo, useState } from "react";
import { useCase } from "@/components/case-context";
import { FactTable, STATUS_META } from "@/components/fact-table";
import { NotAnalyzed } from "@/components/not-analyzed";
import { Card, CardBody, CardHeader, CardTitle } from "@/components/ui/primitives";
import type { FactStatus } from "@/lib/types";
import { cn } from "@/lib/utils";

const ORDER: FactStatus[] = ["verified", "user_corrected", "seller_claim", "user_claim", "unverified", "contradicted"];

export default function VerificationPage() {
  const { facts, hasAnalysis } = useCase();
  const [filter, setFilter] = useState<FactStatus | "all">("all");
  const real = useMemo(() => facts.filter((f) => f.field !== "important_statement"), [facts]);
  const statements = useMemo(() => facts.filter((f) => f.field === "important_statement"), [facts]);
  const counts = useMemo(() => Object.fromEntries(ORDER.map((s) => [s, real.filter((f) => f.status === s).length])) as Record<FactStatus, number>, [real]);
  if (!hasAnalysis) return <NotAnalyzed />;
  const shown = filter === "all" ? real : real.filter((f) => f.status === filter);

  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {ORDER.map((s) => (
          <button key={s} onClick={() => setFilter(filter === s ? "all" : s)} className={cn("rounded-xl border bg-white p-4 text-left shadow-card transition-colors", filter === s ? "border-navy-900 ring-2 ring-navy-900/10" : "border-slate-200 hover:border-slate-400")} aria-pressed={filter === s}>
            <div className="flex items-baseline justify-between"><span className="font-semibold text-navy-900">{STATUS_META[s].label}</span><span className="text-2xl font-bold text-navy-900">{counts[s]}</span></div>
            <p className="mt-1 text-xs text-slate-500">{STATUS_META[s].help}</p>
          </button>
        ))}
      </div>
      <Card>
        <CardHeader><CardTitle>{filter === "all" ? "All extracted facts" : STATUS_META[filter].label} ({shown.length})</CardTitle></CardHeader>
        {shown.length ? <FactTable facts={shown} editable /> : <CardBody className="text-sm text-slate-500">Nothing in this category.</CardBody>}
      </Card>
      {statements.length > 0 && (
        <Card>
          <CardHeader><CardTitle>Notable statements</CardTitle><p className="text-xs text-slate-500">Quoted sentences. Claims by the seller or by you are shown as claims, never as verified facts.</p></CardHeader>
          <FactTable facts={statements} />
        </Card>
      )}
    </div>
  );
}
