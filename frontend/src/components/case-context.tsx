"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import type { CaseRow, Doc, Fact, Finding, GapReport, TimelineEvent } from "@/lib/types";
import { SourceViewer, type SourceTarget } from "@/components/source-viewer";

interface CaseState {
  caseRow: CaseRow | null;
  docs: Doc[];
  facts: Fact[];
  findings: Finding[];
  events: TimelineEvent[];
  gaps: GapReport | null;
  loading: boolean;
  error: string;
  analyzing: boolean;
  analyzeWarnings: string[];
  refresh: () => Promise<void>;
  analyze: () => Promise<void>;
  openSource: (t: SourceTarget) => void;
  hasAnalysis: boolean;
}

const Ctx = createContext<CaseState | null>(null);

export function useCase(): CaseState {
  const v = useContext(Ctx);
  if (!v) throw new Error("useCase must be used inside CaseProvider");
  return v;
}

export function CaseProvider({ caseId, children }: { caseId: string; children: React.ReactNode }) {
  const [caseRow, setCaseRow] = useState<CaseRow | null>(null);
  const [docs, setDocs] = useState<Doc[]>([]);
  const [facts, setFacts] = useState<Fact[]>([]);
  const [findings, setFindings] = useState<Finding[]>([]);
  const [events, setEvents] = useState<TimelineEvent[]>([]);
  const [gaps, setGaps] = useState<GapReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [analyzing, setAnalyzing] = useState(false);
  const [analyzeWarnings, setWarnings] = useState<string[]>([]);
  const [source, setSource] = useState<SourceTarget | null>(null);

  const refresh = useCallback(async () => {
    try {
      const [c, f, fi, ev, g] = await Promise.all([api.getCase(caseId), api.facts(caseId), api.findings(caseId), api.timeline(caseId), api.gaps(caseId)]);
      setCaseRow(c.case);
      setDocs(c.documents);
      setFacts(f);
      setFindings(fi);
      setEvents(ev);
      setGaps(g);
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load case");
    } finally {
      setLoading(false);
    }
  }, [caseId]);

  useEffect(() => { refresh(); }, [refresh]);

  const analyze = useCallback(async () => {
    setAnalyzing(true);
    setError("");
    try {
      const res = await api.analyze(caseId);
      setWarnings(res.warnings);
      await refresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Analysis failed");
    } finally {
      setAnalyzing(false);
    }
  }, [caseId, refresh]);

  const value = useMemo<CaseState>(
    () => ({
      caseRow, docs, facts, findings, events, gaps, loading, error, analyzing, analyzeWarnings, refresh, analyze,
      openSource: setSource,
      hasAnalysis: Boolean(caseRow && caseRow.last_analyzed_at),
    }),
    [caseRow, docs, facts, findings, events, gaps, loading, error, analyzing, analyzeWarnings, refresh, analyze],
  );

  return (
    <Ctx.Provider value={value}>
      {children}
      {source && <SourceViewer target={source} facts={facts} onClose={() => setSource(null)} />}
    </Ctx.Provider>
  );
}
