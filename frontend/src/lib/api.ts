import { getAccessToken } from "./supabase";
import type { CaseRow, CaseSummary, DashboardData, Doc, DocType, Fact, Finding, GapReport, HealthInfo, ReportModel, TimelineEvent, UploadResult } from "./types";

export const API_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function authHeaders(): Promise<Record<string, string>> {
  const token = await getAccessToken();
  return token ? { Authorization: `Bearer ${token}` } : {};
}

function detailOf(body: unknown, fallback: string): string {
  if (body && typeof body === "object" && "detail" in body) {
    const d = (body as { detail: unknown }).detail;
    if (typeof d === "string") return d;
    if (Array.isArray(d) && d[0] && typeof d[0] === "object" && "msg" in d[0]) return String((d[0] as { msg: unknown }).msg);
  }
  return fallback;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { ...(init.body && !(init.body instanceof FormData) ? { "Content-Type": "application/json" } : {}), ...(await authHeaders()), ...(init.headers || {}) },
    });
  } catch {
    throw new ApiError(0, `Cannot reach the ClaimKit AI backend at ${API_URL}. Is it running?`);
  }
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, detailOf(body, `Request failed (${res.status})`));
  return body as T;
}

async function blob(path: string): Promise<Blob> {
  const res = await fetch(`${API_URL}${path}`, { headers: await authHeaders() });
  if (!res.ok) throw new ApiError(res.status, `Download failed (${res.status})`);
  return res.blob();
}

export const api = {
  health: () => request<HealthInfo>("/api/health"),
  dashboard: () => request<DashboardData>("/api/dashboard"),
  listCases: () => request<CaseRow[]>("/api/cases"),
  createCase: (body: { title: string; product_name?: string; seller_name?: string; description?: string }) =>
    request<CaseRow>("/api/cases", { method: "POST", body: JSON.stringify(body) }),
  getCase: (id: string) => request<{ case: CaseRow; documents: Doc[] }>(`/api/cases/${id}`),
  deleteCase: (id: string) => request<void>(`/api/cases/${id}`, { method: "DELETE" }),
  loadDemo: () => request<{ case_id: string }>("/api/demo/load", { method: "POST" }),
  analyze: (id: string) => request<{ facts: number; findings: number; events: number; score: number; warnings: string[] }>(`/api/cases/${id}/analyze`, { method: "POST" }),
  facts: (id: string) => request<Fact[]>(`/api/cases/${id}/facts`),
  findings: (id: string) => request<Finding[]>(`/api/cases/${id}/findings`),
  timeline: (id: string) => request<TimelineEvent[]>(`/api/cases/${id}/timeline`),
  gaps: (id: string) => request<GapReport>(`/api/cases/${id}/gaps`),
  summary: (id: string) => request<CaseSummary>(`/api/cases/${id}/summary`),
  correctFact: (factId: string, value: string) => request<{ fact: Fact }>(`/api/facts/${factId}`, { method: "PATCH", body: JSON.stringify({ value }) }),
  deleteDocument: (id: string) => request<void>(`/api/documents/${id}`, { method: "DELETE" }),
  setDocumentType: (id: string, docType: DocType) => request<Doc>(`/api/documents/${id}/type?doc_type=${encodeURIComponent(docType)}`, { method: "PATCH" }),
  setDocumentText: (id: string, pages: string[], docType?: DocType) =>
    request<Doc>(`/api/documents/${id}/text`, { method: "PUT", body: JSON.stringify({ pages, doc_type: docType }) }),
  documentText: (id: string) => request<{ document: Doc; pages: string[]; facts: Fact[] }>(`/api/documents/${id}/text`),
  documentFile: (id: string) => blob(`/api/documents/${id}/file`),
  report: (id: string, lang: string, redact: boolean) => request<ReportModel>(`/api/cases/${id}/report?lang=${lang}&redact=${redact}`),
  reportPdf: (id: string, lang: string, redact: boolean) => blob(`/api/cases/${id}/report.pdf?lang=${lang}&redact=${redact}`),
};

export const MAX_UPLOAD_MB = 10;
export const ALLOWED_EXT = [".pdf", ".jpg", ".jpeg", ".png"];

/** Upload with per-file progress (fetch cannot report upload progress, XHR can). */
export async function uploadDocuments(caseId: string, files: File[], onProgress: (pct: number) => void): Promise<UploadResult> {
  const headers = await authHeaders();
  return new Promise((resolve, reject) => {
    const form = new FormData();
    files.forEach((f) => form.append("files", f));
    const xhr = new XMLHttpRequest();
    xhr.open("POST", `${API_URL}/api/cases/${caseId}/documents`);
    Object.entries(headers).forEach(([k, v]) => xhr.setRequestHeader(k, v));
    xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(Math.round((e.loaded / e.total) * 100));
    xhr.onerror = () => reject(new ApiError(0, `Cannot reach the ClaimKit AI backend at ${API_URL}. Is it running?`));
    xhr.onload = () => {
      let body: unknown = null;
      try { body = JSON.parse(xhr.responseText); } catch { /* ignore */ }
      if (xhr.status >= 200 && xhr.status < 300) resolve(body as UploadResult);
      else reject(new ApiError(xhr.status, detailOf(body, `Upload failed (${xhr.status})`)));
    };
    xhr.send(form);
  });
}

export function downloadBlob(b: Blob, filename: string) {
  const url = URL.createObjectURL(b);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 5000);
}
