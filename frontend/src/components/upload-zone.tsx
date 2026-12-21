"use client";

import { CheckCircle2, UploadCloud, XCircle } from "lucide-react";
import { useRef, useState } from "react";
import { Progress } from "@/components/ui/primitives";
import { ALLOWED_EXT, MAX_UPLOAD_MB, uploadDocuments } from "@/lib/api";
import { cn, fmtBytes } from "@/lib/utils";

interface Item { name: string; size: number; state: "queued" | "uploading" | "done" | "error"; message?: string }

export function UploadZone({ caseId, onUploaded }: { caseId: string; onUploaded: () => void }) {
  const input = useRef<HTMLInputElement>(null);
  const [drag, setDrag] = useState(false);
  const [items, setItems] = useState<Item[]>([]);
  const [progress, setProgress] = useState(0);
  const busy = items.some((i) => i.state === "uploading");

  async function handle(list: FileList | File[]) {
    const files = Array.from(list);
    if (!files.length) return;
    const initial: Item[] = [];
    const valid: File[] = [];
    for (const f of files) {
      const ext = "." + (f.name.split(".").pop() || "").toLowerCase();
      if (!ALLOWED_EXT.includes(ext)) initial.push({ name: f.name, size: f.size, state: "error", message: "Only PDF, JPG and PNG files are allowed" });
      else if (f.size > MAX_UPLOAD_MB * 1024 * 1024) initial.push({ name: f.name, size: f.size, state: "error", message: `Larger than ${MAX_UPLOAD_MB} MB` });
      else { initial.push({ name: f.name, size: f.size, state: "uploading" }); valid.push(f); }
    }
    setItems(initial);
    setProgress(0);
    if (!valid.length) return;
    try {
      const res = await uploadDocuments(caseId, valid, setProgress);
      const rejected = new Map(res.rejected.map((r) => [r.filename, r.reason]));
      setItems((prev) => prev.map((i) => i.state !== "uploading" ? i : rejected.has(i.name) ? { ...i, state: "error", message: rejected.get(i.name) } : { ...i, state: "done" }));
      onUploaded();
    } catch (e) {
      const msg = e instanceof Error ? e.message : "Upload failed";
      setItems((prev) => prev.map((i) => i.state === "uploading" ? { ...i, state: "error", message: msg } : i));
    }
  }

  return (
    <div>
      <div
        onDragOver={(e) => { e.preventDefault(); setDrag(true); }}
        onDragLeave={() => setDrag(false)}
        onDrop={(e) => { e.preventDefault(); setDrag(false); void handle(e.dataTransfer.files); }}
        className={cn("flex cursor-pointer flex-col items-center gap-2 rounded-xl border-2 border-dashed px-6 py-10 text-center transition-colors", drag ? "border-navy-700 bg-navy-50" : "border-slate-300 bg-white hover:border-navy-700")}
        onClick={() => input.current?.click()}
        role="button"
        tabIndex={0}
        onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
        aria-label="Upload documents"
      >
        <UploadCloud className="h-9 w-9 text-navy-700" aria-hidden />
        <p className="font-medium text-navy-900">Drag and drop documents here, or click to browse</p>
        <p className="text-sm text-slate-500">Invoices, warranty cards, payment receipts, seller emails, chat screenshots · PDF, JPG, PNG · up to {MAX_UPLOAD_MB} MB each</p>
        <input ref={input} type="file" multiple accept={ALLOWED_EXT.join(",")} className="hidden" onChange={(e) => { if (e.target.files) void handle(e.target.files); e.target.value = ""; }} />
      </div>
      {items.length > 0 && (
        <ul className="mt-3 space-y-2" aria-live="polite">
          {busy && <li><Progress value={progress} /></li>}
          {items.map((i, idx) => (
            <li key={idx} className="flex items-center gap-2 text-sm">
              {i.state === "done" ? <CheckCircle2 className="h-4 w-4 text-verified" aria-label="Uploaded" /> : i.state === "error" ? <XCircle className="h-4 w-4 text-danger" aria-label="Failed" /> : <UploadCloud className="h-4 w-4 animate-pulse text-navy-700" aria-label="Uploading" />}
              <span className="truncate font-medium text-navy-900">{i.name}</span>
              <span className="text-slate-500">{fmtBytes(i.size)}</span>
              {i.message && <span className="text-danger">{i.message}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
