"use client";

import { AlertTriangle, ArrowRight, FileCheck2, FolderOpen, Play, Plus, Search, Trash2 } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { Badge, Button, Card, CardBody, CardHeader, CardTitle, EmptyState, ErrorBanner, Spinner } from "@/components/ui/primitives";
import { api } from "@/lib/api";
import type { CaseRow, DashboardData } from "@/lib/types";
import { fmtDateTime } from "@/lib/utils";

const statusTone = { open: "warn", analyzed: "info", report_ready: "verified" } as const;
const statusLabel = { open: "Needs analysis", analyzed: "Analyzed", report_ready: "Report ready" } as const;

function Stat({ icon: Icon, label, value, tone }: { icon: typeof FolderOpen; label: string; value: number; tone: string }) {
  return (
    <Card>
      <CardBody className="flex items-center gap-4">
        <span className={`flex h-11 w-11 items-center justify-center rounded-xl ${tone}`}><Icon className="h-5 w-5" aria-hidden /></span>
        <div><p className="text-2xl font-bold text-navy-900">{value}</p><p className="text-sm text-slate-500">{label}</p></div>
      </CardBody>
    </Card>
  );
}

export default function Dashboard() {
  const router = useRouter();
  const [data, setData] = useState<DashboardData | null>(null);
  const [cases, setCases] = useState<CaseRow[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [demoBusy, setDemoBusy] = useState(false);

  const load = useCallback(async () => {
    try {
      const [d, c] = await Promise.all([api.dashboard(), api.listCases()]);
      setData(d);
      setCases(c);
      setError("");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load");
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => { load(); }, [load]);

  async function loadDemo() {
    setDemoBusy(true);
    try {
      const { case_id } = await api.loadDemo();
      router.push(`/cases/${case_id}/contradictions`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load the demo");
      setDemoBusy(false);
    }
  }

  async function remove(id: string, title: string) {
    if (!confirm(`Delete "${title}" and all its documents? This cannot be undone.`)) return;
    try { await api.deleteCase(id); await load(); } catch (e) { setError(e instanceof Error ? e.message : "Delete failed"); }
  }

  if (loading) return <Spinner />;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div><h1 className="text-2xl font-bold text-navy-900">Dashboard</h1><p className="text-sm text-slate-500">Your dispute cases and evidence at a glance.</p></div>
        <div className="flex gap-2">
          <Button onClick={loadDemo} loading={demoBusy}><Play className="h-4 w-4" /> 1-Click NovaBook X14 Demo</Button>
          <Link href="/cases/new"><Button variant="outline"><Plus className="h-4 w-4" /> New case</Button></Link>
        </div>
      </div>
      {error && <ErrorBanner message={error} />}

      {data && (
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Stat icon={FolderOpen} label="Total cases" value={data.total_cases} tone="bg-navy-50 text-navy-900" />
          <Stat icon={FileCheck2} label="Documents processed" value={data.documents_processed} tone="bg-verified-soft text-verified" />
          <Stat icon={AlertTriangle} label="Evidence findings" value={data.evidence_findings} tone="bg-danger-soft text-danger" />
          <Stat icon={Search} label="Pending evidence items" value={data.pending_evidence} tone="bg-warn-soft text-warn" />
        </div>
      )}

      <Card>
        <CardHeader><CardTitle>Recent cases</CardTitle></CardHeader>
        {cases.length === 0 ? (
          <CardBody>
            <EmptyState icon={<FolderOpen className="h-8 w-8" />} title="No cases yet">
              Create a case and upload your invoice, warranty and seller messages, or load the fictional demo case to see the full workflow in seconds.
            </EmptyState>
          </CardBody>
        ) : (
          <ul className="divide-y divide-slate-100">
            {cases.map((c) => (
              <li key={c.id} className="flex flex-wrap items-center gap-3 px-5 py-4">
                <Link href={`/cases/${c.id}`} className="min-w-0 flex-1 group">
                  <p className="truncate font-medium text-navy-900 group-hover:underline">{c.title}</p>
                  <p className="text-xs text-slate-500">{c.document_count ?? 0} documents · {c.finding_count ?? 0} findings · created {fmtDateTime(c.created_at)}</p>
                </Link>
                {c.score != null && <span className="text-sm text-slate-600">Completeness <b className="text-navy-900">{c.score}</b>/100</span>}
                <Badge tone={statusTone[c.status]}>{statusLabel[c.status]}</Badge>
                <Link href={`/cases/${c.id}`} aria-label={`Open ${c.title}`}><ArrowRight className="h-4 w-4 text-slate-400" /></Link>
                <button onClick={() => remove(c.id, c.title)} aria-label={`Delete ${c.title}`} className="text-slate-400 hover:text-danger"><Trash2 className="h-4 w-4" /></button>
              </li>
            ))}
          </ul>
        )}
      </Card>
    </div>
  );
}
