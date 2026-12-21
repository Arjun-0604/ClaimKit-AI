"use client";

import { ArrowRight, Loader2 } from "lucide-react";
import { useRouter } from "next/navigation";
import { useRef, useState } from "react";
import { api } from "@/lib/api";

interface DemoLaunchButtonProps {
  label?: string;
  className?: string;
}

/** Directly loads (or reuses) the NovaBook X14 demo case and navigates straight to contradictions. */
export function DemoLaunchButton({ label = "Try the demo case", className }: DemoLaunchButtonProps) {
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const inFlight = useRef(false);

  async function handleLaunch() {
    if (inFlight.current) return;
    inFlight.current = true;
    setBusy(true);
    setError("");
    try {
      const { case_id } = await api.loadDemo();
      router.push(`/cases/${case_id}/contradictions`);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not load the demo case. Please try again.");
      setBusy(false);
      inFlight.current = false;
    }
  }

  return (
    <div className="flex flex-col items-start gap-2">
      <button
        type="button"
        onClick={handleLaunch}
        disabled={busy}
        className={
          className ??
          "inline-flex items-center gap-2 rounded-lg bg-emerald-500 px-6 py-3 font-semibold text-navy-950 transition-colors hover:bg-emerald-400 disabled:cursor-not-allowed disabled:opacity-75"
        }
      >
        {busy ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : null}
        <span>{busy ? "Loading demo case…" : label}</span>
        {!busy ? <ArrowRight className="h-4 w-4" aria-hidden /> : null}
      </button>
      {error && (
        <p role="alert" className="max-w-md rounded-md border border-red-400/40 bg-red-950/50 px-3 py-1.5 text-xs text-red-100">
          {error}
        </p>
      )}
    </div>
  );
}
