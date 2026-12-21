"use client";

import { ArrowLeft, Cpu, FileDown, FileStack, GitCompareArrows, ListChecks, Loader2, ShieldAlert, ShieldCheck, Waypoints } from "lucide-react";
import Link from "next/link";
import { useParams, usePathname } from "next/navigation";
import { CaseProvider, useCase } from "@/components/case-context";
import { Badge, Button, ErrorBanner, Spinner } from "@/components/ui/primitives";
import { cn } from "@/lib/utils";

const tabs = [
  { slug: "", label: "Documents", icon: FileStack },
  { slug: "analysis", label: "AI analysis", icon: Cpu },
  { slug: "verification", label: "Verification", icon: ShieldCheck },
  { slug: "contradictions", label: "Contradictions", icon: GitCompareArrows },
  { slug: "timeline", label: "Timeline", icon: Waypoints },
  { slug: "gaps", label: "Evidence gaps", icon: ListChecks },
  { slug: "report", label: "Report", icon: FileDown },
];

function Shell({ id, children }: { id: string; children: React.ReactNode }) {
  const pathname = usePathname();
  const { caseRow, loading, error, analyze, analyzing, docs, findings } = useCase();
  if (loading) return <Spinner label="Loading case…" />;
  if (!caseRow) return <div className="space-y-3"><ErrorBanner message={error || "Case not found"} /><Link href="/dashboard" className="text-sm underline">Back to dashboard</Link></div>;
  const stale = caseRow.status === "open" && docs.length > 0;
  const high = findings.filter((f) => f.severity === "high").length;
  return (
    <div className="space-y-5">
      <Link href="/dashboard" className="inline-flex items-center gap-1 text-sm text-slate-500 hover:text-navy-900"><ArrowLeft className="h-4 w-4" /> Dashboard</Link>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0">
          <h1 className="truncate text-2xl font-bold text-navy-900">{caseRow.title}</h1>
          <p className="mt-1 flex flex-wrap items-center gap-2 text-sm text-slate-500">
            {caseRow.product_name && <span>{caseRow.product_name}</span>}
            {caseRow.seller_name && <span>· {caseRow.seller_name}</span>}
            {high > 0 && <Badge tone="danger"><ShieldAlert className="h-3 w-3" /> {high} high-severity finding{high > 1 ? "s" : ""}</Badge>}
          </p>
        </div>
        <Button onClick={analyze} loading={analyzing} disabled={docs.length === 0} variant={stale ? "success" : "outline"}>
          {analyzing ? <>Analyzing…</> : stale ? "Run AI analysis" : "Re-run analysis"}
        </Button>
      </div>
      {analyzing && <p className="flex items-center gap-2 text-sm text-slate-500"><Loader2 className="h-4 w-4 animate-spin" /> Extracting facts, checking contradictions, building timeline…</p>}
      {error && <ErrorBanner message={error} />}
      <nav aria-label="Case sections" className="-mx-1 overflow-x-auto">
        <ul className="flex min-w-max gap-1 border-b border-slate-200 px-1">
          {tabs.map(({ slug, label, icon: Icon }) => {
            const href = `/cases/${id}${slug ? `/${slug}` : ""}`;
            const active = pathname === href;
            return (
              <li key={slug}>
                <Link href={href} aria-current={active ? "page" : undefined} className={cn("-mb-px flex items-center gap-2 border-b-2 px-3 py-2.5 text-sm font-medium transition-colors", active ? "border-navy-900 text-navy-900" : "border-transparent text-slate-500 hover:text-navy-900")}>
                  <Icon className="h-4 w-4" aria-hidden /> {label}
                </Link>
              </li>
            );
          })}
        </ul>
      </nav>
      <div className="animate-fadeUp">{children}</div>
    </div>
  );
}

export default function CaseLayout({ children }: { children: React.ReactNode }) {
  const { id } = useParams<{ id: string }>();
  return <CaseProvider caseId={id}><Shell id={id}>{children}</Shell></CaseProvider>;
}
