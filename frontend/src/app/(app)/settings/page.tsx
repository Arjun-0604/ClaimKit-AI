"use client";

import { CheckCircle2, XCircle } from "lucide-react";
import { useEffect, useState } from "react";
import { Badge, Card, CardBody, CardHeader, CardTitle, ErrorBanner, Spinner } from "@/components/ui/primitives";
import { API_URL, api } from "@/lib/api";
import { authConfigured, getSupabase } from "@/lib/supabase";
import type { HealthInfo } from "@/lib/types";

function Row({ label, ok, detail }: { label: string; ok: boolean; detail: string }) {
  return (
    <li className="flex items-start gap-3 px-5 py-3">
      {ok ? <CheckCircle2 className="mt-0.5 h-5 w-5 shrink-0 text-verified" aria-label="Available" /> : <XCircle className="mt-0.5 h-5 w-5 shrink-0 text-warn" aria-label="Not available" />}
      <div><p className="font-medium text-navy-900">{label}</p><p className="text-sm text-slate-500">{detail}</p></div>
    </li>
  );
}

export default function SettingsPage() {
  const [health, setHealth] = useState<HealthInfo | null>(null);
  const [email, setEmail] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    api.health().then(setHealth).catch((e) => setError(e instanceof Error ? e.message : "Backend unreachable"));
    getSupabase()?.auth.getUser().then(({ data }) => setEmail(data.user?.email ?? ""));
  }, []);

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <div><h1 className="text-2xl font-bold text-navy-900">Settings</h1><p className="text-sm text-slate-500">Account and system status. API keys are configured on the server and are never shown here.</p></div>
      <Card>
        <CardHeader><CardTitle>Account</CardTitle></CardHeader>
        <CardBody className="space-y-1 text-sm">
          <p><span className="text-slate-500">Mode:</span> {authConfigured ? <Badge tone="verified">Signed-in (Supabase)</Badge> : <Badge tone="warn">Local demo mode</Badge>}</p>
          {email && <p><span className="text-slate-500">Email:</span> {email}</p>}
          <p><span className="text-slate-500">Backend:</span> <code className="rounded bg-slate-100 px-1.5 py-0.5">{API_URL}</code></p>
        </CardBody>
      </Card>
      <Card>
        <CardHeader><CardTitle>System status</CardTitle></CardHeader>
        {error && <CardBody><ErrorBanner message={error} /></CardBody>}
        {!health && !error && <Spinner />}
        {health && (
          <ul className="divide-y divide-slate-100">
            <Row label="Backend API" ok detail={`Authentication: ${health.auth}. Upload limit ${health.max_upload_mb} MB.`} />
            <Row label="Gemini AI extraction" ok={health.ai_available} detail={health.ai_available ? "Gemini adds grounded facts on top of the rules." : "Not configured: using the offline rule-based extractor (set GEMINI_API_KEY and AI_PROVIDER=gemini in backend/.env)."} />
            <Row label="OCR for scans and screenshots" ok={health.ocr_available} detail={health.ocr_available ? "Tesseract is available." : "Tesseract not found: image-only documents will ask for manual text. Install Tesseract (see README)."} />
            <Row label="Tamil font for PDF reports" ok={health.tamil_pdf_font} detail={health.tamil_pdf_font ? "Tamil summaries render in the PDF." : "Font file missing: Tamil appears in the on-screen preview only. See README, 'Tamil font'."} />
          </ul>
        )}
      </Card>
    </div>
  );
}
