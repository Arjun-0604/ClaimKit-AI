export type DocType =
  | "invoice" | "warranty_certificate" | "payment_proof" | "seller_response" | "complaint_record"
  | "defect_evidence" | "chat_screenshot" | "product_listing" | "other";

export const DOC_TYPE_LABELS: Record<DocType, string> = {
  invoice: "Invoice",
  warranty_certificate: "Warranty certificate",
  payment_proof: "Payment proof",
  seller_response: "Seller response",
  complaint_record: "Complaint record",
  defect_evidence: "Defect evidence",
  chat_screenshot: "Chat screenshot",
  product_listing: "Product listing",
  other: "Other",
};

export interface Doc {
  id: string;
  case_id: string;
  filename: string;
  mime_type: string;
  size_bytes: number;
  sha256: string;
  doc_type: DocType;
  classification_confidence: number;
  status: "uploaded" | "processing" | "processed" | "needs_text" | "failed";
  status_detail: string;
  page_count: number;
  text_source: "pdf_text" | "ocr" | "manual" | "none";
  uploaded_at: string;
  text_preview: string;
}

export interface CaseRow {
  id: string;
  title: string;
  product_name: string;
  seller_name: string;
  description: string;
  status: "open" | "analyzed" | "report_ready";
  created_at: string;
  updated_at: string;
  last_analyzed_at: string | null;
  document_count?: number;
  finding_count?: number;
  score?: number | null;
}

export type FactStatus = "verified" | "seller_claim" | "user_claim" | "unverified" | "contradicted" | "user_corrected";

export interface Fact {
  id: string;
  case_id: string;
  document_id: string;
  field: string;
  value: string;
  normalized_value: string | null;
  supporting_text: string;
  page: number;
  char_start: number | null;
  char_end: number | null;
  confidence: number;
  status: FactStatus;
  asserted_by: "record" | "seller" | "user";
  extraction_method: "rule" | "gemini" | "manual";
}

export interface EvidenceRef {
  fact_id: string;
  document_id: string;
  document_name: string;
  page: number;
  text: string;
  field: string;
  value: string;
}

export interface Finding {
  id: string;
  type: string;
  severity: "high" | "medium" | "low" | "info";
  title: string;
  explanation: string;
  fact_ids: string[];
  evidence: EvidenceRef[];
  verification_status: "rule_verified" | "needs_review";
}

export interface TimelineEvent {
  id: string;
  date: string | null;
  date_certain: boolean;
  kind: string;
  title: string;
  detail: string;
  party: "record" | "seller" | "user" | "system";
  disputed: boolean;
  evidence: EvidenceRef[];
}

export interface GapPageRef {
  document_id: string;
  filename: string;
  page: number;
  quote: string;
}

export interface GapItem {
  key: string;
  label: string;
  weight: number;
  status: "found" | "missing";
  document_ids: string[];
  page_refs?: GapPageRef[];
  suggestion: string;
}

export interface GapReport {
  items: GapItem[];
  score: number;
  formula: string;
  disclaimer: string;
}

export interface DashboardData {
  total_cases: number;
  documents_processed: number;
  documents_total: number;
  evidence_findings: number;
  contradictions: number;
  pending_evidence: number;
  recent_cases: { id: string; title: string; status: string; created_at: string }[];
  status_breakdown: Record<string, number>;
}

export interface UploadResult {
  documents: Doc[];
  rejected: { filename: string; reason: string }[];
}

export interface ReportModel {
  generated_at: string;
  language: "en" | "ta" | "both";
  redacted: boolean;
  case: { id: string; title: string; description: string };
  summary: { en: string; ta: string };
  product: { name: string | null; seller: string | null };
  purchase: { date: string | null; amount: string | null; warranty_duration_months: number | null; warranty_expiry_per_records: string | null };
  timeline: { date: string; title: string; detail: string; party: string; disputed: boolean; sources: string[] }[];
  evidence: { fact_id: string; field: string; value: string; document: string; page: number; supporting_text: string; status: string; confidence: number }[];
  statements: { fact_id: string; value: string; document: string; page: number; status: string }[];
  findings: { id: string; type: string; severity: "high" | "medium" | "low" | "info"; title: string; explanation: string; evidence: { document: string; page: number; text: string; fact_id: string }[] }[];
  gaps: GapReport;
  documents: { id: string; filename: string; type: string; sha256: string; pages: number }[];
  next_steps: string[];
  disclaimer: string;
}

export interface HealthInfo {
  status: string;
  auth: string;
  ai_provider: string;
  ai_available: boolean;
  ocr_provider: string;
  ocr_available: boolean;
  tamil_pdf_font: boolean;
  max_upload_mb: number;
}

export interface CaseSummary {
  source: string;
  headline: string;
  executive_summary: string;
  key_contradictions: string[];
  recommended_next_steps: string[];
  cited_fact_ids: string[];
  unverified_citations_dropped: number;
  grounding_verified: boolean;
  trust: {
    facts_total: number;
    facts_grounded: number;
    facts_verified?: number;
    unverified_count: number;
    seller_claim_count?: number;
    user_claim_count?: number;
    contradiction_count: number;
    readiness_score: number;
  };
}
