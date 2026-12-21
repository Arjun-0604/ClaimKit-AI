"use client";

import { useMemo } from "react";
import { useCase } from "@/components/case-context";
import { FactTable } from "@/components/fact-table";
import { NotAnalyzed } from "@/components/not-analyzed";
import { Badge, Card, CardBody, CardHeader, CardTitle } from "@/components/ui/primitives";
import { DOC_TYPE_LABELS } from "@/lib/types";
import { fmtBytes } from "@/lib/utils";

export default function AnalysisWorkspace() {
  const { facts, docs, hasAnalysis, analyzeWarnings } = useCase();
  const byDoc = useMemo(() => docs.map((d) => ({ d, facts: facts.filter((f) => f.document_id === d.id) })), [docs, facts]);
  if (!hasAnalysis) return <NotAnalyzed />;
  return (
    <div className="space-y-5">
      <p className="text-sm text-slate-600">Every value below was read from your documents and keeps its source quote, page and status. Click a source to see it highlighted; use the pencil to correct a value (verification re-runs automatically).</p>
      {analyzeWarnings.length > 0 && (
        <Card className="border-warn/40"><CardBody className="space-y-1 text-sm text-warn"><p className="font-semibold">Extraction notes</p>{analyzeWarnings.map((w, i) => <p key={i}>{w}</p>)}</CardBody></Card>
      )}
      {byDoc.map(({ d, facts: fs }) => (
        <Card key={d.id}>
          <CardHeader className="flex-row flex-wrap items-center justify-between gap-2">
            <CardTitle>{d.filename}</CardTitle>
            <div className="flex items-center gap-2 text-xs text-slate-500"><Badge>{DOC_TYPE_LABELS[d.doc_type]}</Badge> {fmtBytes(d.size_bytes)} · text from {d.text_source.replace("_", " ")}</div>
          </CardHeader>
          {fs.length ? <FactTable facts={fs} editable /> : <CardBody className="text-sm text-slate-500">No facts could be extracted from this document{d.status !== "processed" ? ` (${d.status.replace("_", " ")})` : ""}. Nothing is invented when a field is absent.</CardBody>}
        </Card>
      ))}
    </div>
  );
}
