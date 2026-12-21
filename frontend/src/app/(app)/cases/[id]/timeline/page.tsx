"use client";

import { AlertTriangle, CircleHelp } from "lucide-react";
import { useCase } from "@/components/case-context";
import { NotAnalyzed } from "@/components/not-analyzed";
import { Badge, Card, EmptyState } from "@/components/ui/primitives";
import { cn, fmtDate } from "@/lib/utils";

const PARTY = { record: "Record", seller: "Seller", user: "You", system: "System" } as const;

export default function TimelinePage() {
  const { events, hasAnalysis, openSource } = useCase();
  if (!hasAnalysis) return <NotAnalyzed />;
  if (!events.length) return <EmptyState title="No dated events found">None of the documents contained a date the extractor could ground in text. Correct values on the AI analysis tab or add more documents.</EmptyState>;

  return (
    <div className="space-y-4">
      <p className="text-sm text-slate-600">Events are ordered by date. Disputed events (red) conflict with another document, and uncertain dates are marked. Click a source to open it.</p>
      <ol className="relative space-y-4 border-l-2 border-slate-200 pl-6">
        {events.map((e) => (
          <li key={e.id} className="relative">
            <span className={cn("absolute -left-[33px] top-5 h-4 w-4 rounded-full border-4 border-white", e.disputed ? "bg-danger" : e.party === "seller" ? "bg-warn" : "bg-verified")} aria-hidden />
            <Card className={cn("p-4", e.disputed && "border-danger/40")}>
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-sm font-semibold text-navy-900">{fmtDate(e.date)}</span>
                <Badge tone={e.party === "seller" ? "warn" : e.party === "user" ? "info" : "verified"}>{PARTY[e.party]}</Badge>
                {e.disputed && <Badge tone="danger"><AlertTriangle className="h-3 w-3" /> Disputed</Badge>}
                {!e.date_certain && <Badge tone="neutral"><CircleHelp className="h-3 w-3" /> Uncertain date, needs review</Badge>}
              </div>
              <p className="mt-1 font-medium text-navy-900">{e.title}</p>
              {e.detail && <p className="text-sm text-slate-500">{e.detail}</p>}
              <div className="mt-3 space-y-1.5">
                {e.evidence.map((ev) => (
                  <button key={ev.fact_id} onClick={() => openSource({ documentId: ev.document_id, page: ev.page, factId: ev.fact_id, quote: ev.text })} className="block w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-left text-sm hover:border-navy-700 hover:bg-white">
                    <span className="text-slate-800">“{ev.text}”</span>
                    <span className="mt-0.5 block text-xs text-slate-500">{ev.document_name} · page {ev.page}</span>
                  </button>
                ))}
              </div>
            </Card>
          </li>
        ))}
      </ol>
    </div>
  );
}
