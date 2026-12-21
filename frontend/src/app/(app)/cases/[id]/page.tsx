"use client";

import { ArrowRight } from "lucide-react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCase } from "@/components/case-context";
import { DocumentList } from "@/components/document-list";
import { UploadZone } from "@/components/upload-zone";
import { Card, CardHeader, CardTitle } from "@/components/ui/primitives";

export default function DocumentsPage() {
  const { id } = useParams<{ id: string }>();
  const { refresh, docs, hasAnalysis, caseRow } = useCase();
  return (
    <div className="space-y-5">
      <UploadZone caseId={id} onUploaded={refresh} />
      <Card>
        <CardHeader><CardTitle>Documents ({docs.length})</CardTitle></CardHeader>
        <DocumentList />
      </Card>
      {docs.length > 0 && (
        <p className="text-sm text-slate-500">
          {caseRow?.status === "open" && docs.length > 0 ? <>Ready? Press <b>Run AI analysis</b> at the top. </> : null}
          {hasAnalysis && <Link href={`/cases/${id}/contradictions`} className="inline-flex items-center gap-1 font-medium text-navy-900 hover:underline">See contradictions <ArrowRight className="h-3.5 w-3.5" /></Link>}
        </p>
      )}
    </div>
  );
}
