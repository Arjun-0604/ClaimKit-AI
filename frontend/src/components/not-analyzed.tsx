"use client";

import { Sparkles } from "lucide-react";
import { useCase } from "@/components/case-context";
import { Button, EmptyState } from "@/components/ui/primitives";

/** Shown on result pages until the first analysis has run. */
export function NotAnalyzed() {
  const { docs, analyze, analyzing } = useCase();
  return (
    <EmptyState icon={<Sparkles className="h-8 w-8" />} title={docs.length ? "Not analyzed yet" : "Upload documents first"}>
      {docs.length ? (
        <div className="space-y-3"><p>Run the AI analysis to extract facts, detect contradictions and build the timeline.</p><Button onClick={analyze} loading={analyzing}>Run AI analysis</Button></div>
      ) : <p>Add at least one document on the Documents tab.</p>}
    </EmptyState>
  );
}
