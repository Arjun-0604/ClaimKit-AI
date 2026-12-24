"use client";

import { CheckCircle2, RefreshCw, ShieldAlert, ShieldCheck, Sparkles } from "lucide-react";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { useCase } from "@/components/case-context";
import { FindingCard } from "@/components/finding-card";
import { NotAnalyzed } from "@/components/not-analyzed";
import { Badge, Button, Card, CardBody, EmptyState } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import type { CaseSummary } from "@/lib/types";

export default function ContradictionsPage() {
  const { id } = useParams<{ id: string }>();
  const { findings, facts, hasAnalysis } = useCase();
  const [summary, setSummary] = useState<CaseSummary | null>(null);
  const [summaryLoading, setSummaryLoading] = useState(false);
  const [summaryError, setSummaryError] = useState("");

  const loadSummary = useCallback(async () => {
    if (!hasAnalysis || !id) return;
    setSummaryLoading(true);
    setSummaryError("");
    try {
      const s = await api.summary(id);
      setSummary(s);
    } catch (e) {
      setSummaryError(e instanceof Error ? e.message : "Could not generate the executive summary.");
    } finally {
      setSummaryLoading(false);
    }
  }, [hasAnalysis, id]);

  useEffect(() => {
    void loadSummary();
  }, [loadSummary]);

  if (!hasAnalysis) return <NotAnalyzed />;

  const groundedCount = facts.filter((f) => f.char_start != null && f.char_end != null).length;
  const verifiedCount = facts.filter((f) => f.status === "verified" || f.status === "user_corrected").length;
  const claimsCount = facts.filter((f) => f.status === "seller_claim" || f.status === "user_claim").length;
  const unverifiedCount = facts.filter((f) => f.status === "unverified").length;
  const main = findings.filter((f) => f.type !== "missing_evidence");
  const conflicts = main.filter((f) => f.severity === "high" || f.severity === "medium");
  const notes = main.filter((f) => f.severity === "low" || f.severity === "info");

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center gap-2 rounded-xl border border-emerald-200 bg-emerald-50/70 px-4 py-3 text-sm text-emerald-950">
        <ShieldCheck className="h-4 w-4 shrink-0 text-verified" aria-hidden />
        <span className="font-semibold">
          {groundedCount}/{facts.length} facts grounded
        </span>
        <span className="text-emerald-700">·</span>
        <span>{verifiedCount} verified</span>
        <span className="text-emerald-700">·</span>
        <span>{claimsCount} claims</span>
        <span className="text-emerald-700">·</span>
        <span>{unverifiedCount} unverified</span>
        <span className="text-emerald-700">·</span>
        <span>{conflicts.length} contradiction{conflicts.length === 1 ? "" : "s"} flagged</span>
        {summary && (
          <Badge tone={summary.grounding_verified ? "verified" : "warn"} className="ml-auto">
            {summary.source === "gemini" ? "Gemini Grounded" : "Deterministic Verified"}
          </Badge>
        )}
      </div>

      {summaryLoading && !summary && (
        <Card className="border-slate-200 bg-white" aria-busy="true" aria-label="Loading executive summary">
          <CardBody className="space-y-3">
            <div className="flex items-center justify-between gap-3">
              <div className="h-5 w-2/3 animate-pulse rounded bg-slate-200" />
              <div className="h-5 w-24 animate-pulse rounded-full bg-slate-200" />
            </div>
            <p className="text-xs font-medium text-slate-500">Generating grounded executive summary from verified facts…</p>
            <div className="space-y-2">
              <div className="h-3.5 w-full animate-pulse rounded bg-slate-100" />
              <div className="h-3.5 w-5/6 animate-pulse rounded bg-slate-100" />
            </div>
          </CardBody>
        </Card>
      )}

      {!summaryLoading && summaryError && !summary && (
        <Card className="border-amber-200 bg-amber-50/60">
          <CardBody className="flex flex-wrap items-center justify-between gap-3 text-sm text-amber-950">
            <span>Executive summary unavailable: {summaryError} Verified contradiction findings below remain accurate.</span>
            <Button variant="outline" size="sm" onClick={() => void loadSummary()}>
              <RefreshCw className="h-3.5 w-3.5" aria-hidden /> Retry summary
            </Button>
          </CardBody>
        </Card>
      )}

      {summary && (
        <Card className="border-slate-200 bg-white">
          <CardBody className="space-y-3">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-2">
                {summary.trust.contradiction_count > 0 ? (
                  <ShieldAlert className="h-5 w-5 shrink-0 text-danger" aria-hidden />
                ) : (
                  <Sparkles className="h-5 w-5 shrink-0 text-navy-900" aria-hidden />
                )}
                <h2 className="text-base font-semibold text-navy-900">{summary.headline}</h2>
              </div>
              <span className="shrink-0 rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                Readiness {summary.trust.readiness_score}/100
              </span>
            </div>
            <p className="text-sm leading-relaxed text-slate-700">{summary.executive_summary}</p>
            {summary.recommended_next_steps.length > 0 && (
              <div className="border-t border-slate-100 pt-3">
                <p className="mb-1.5 text-xs font-semibold uppercase tracking-wide text-slate-500">Recommended next steps</p>
                <ul className="space-y-1 text-sm text-slate-700">
                  {summary.recommended_next_steps.map((step, i) => (
                    <li key={i} className="flex items-start gap-2">
                      <CheckCircle2 className="mt-0.5 h-3.5 w-3.5 shrink-0 text-verified" aria-hidden />
                      <span>{step}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </CardBody>
        </Card>
      )}

      <p className="text-sm text-slate-600">Findings come from deterministic rules over cited facts, so each one points to the exact quote and page it was derived from. Click evidence to open the source document.</p>
      {conflicts.length === 0 && <EmptyState icon={<ShieldCheck className="h-8 w-8 text-verified" />} title="No contradictions detected">The documents are consistent on purchase date, amount and warranty period. Check the Evidence gaps tab for anything still missing.</EmptyState>}
      {conflicts.map((f) => <FindingCard key={f.id} f={f} />)}
      {notes.length > 0 && <h2 className="pt-2 text-sm font-semibold uppercase tracking-wide text-slate-500">Observations</h2>}
      {notes.map((f) => <FindingCard key={f.id} f={f} />)}
    </div>
  );
}
