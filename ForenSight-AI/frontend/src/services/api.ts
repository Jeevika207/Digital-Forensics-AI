import axios from "axios";
import type {
  AuditEventItem,
  CaseItem,
  DashboardStats,
  EvidenceDetail,
  EvidenceSummary,
  ExternalComparisonResult,
  FindingItem,
  HealthResponse,
  IntegrityVerificationResult,
  InvestigatorNote,
  ReportItem,
} from "../types";

export const API_BASE_URL = "/api";

const client = axios.create({
  baseURL: API_BASE_URL,
  timeout: 120000,
});

export function extractErrorMessage(err: unknown): string {
  if (axios.isAxiosError(err)) {
    const detail = err.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (err.message) return err.message;
  }
  if (err instanceof Error) return err.message;
  return "An unexpected error occurred.";
}

export const api = {
  async health(): Promise<HealthResponse> {
    const { data } = await client.get<HealthResponse>("/health");
    return data;
  },

  async dashboard(): Promise<DashboardStats> {
    const { data } = await client.get<DashboardStats>("/dashboard");
    return data;
  },

  async listCases(): Promise<CaseItem[]> {
    const { data } = await client.get<CaseItem[]>("/cases");
    return data;
  },

  async createCase(payload: { name: string; description?: string; lead_investigator?: string }): Promise<CaseItem> {
    const { data } = await client.post<CaseItem>("/cases", payload);
    return data;
  },

  async listEvidence(params?: {
    search?: string;
    evidence_type?: string;
    integrity_status?: string;
    analysis_status?: string;
    case_id?: number;
  }): Promise<EvidenceSummary[]> {
    const { data } = await client.get<EvidenceSummary[]>("/evidence", { params });
    return data;
  },

  async getEvidence(id: number): Promise<EvidenceDetail> {
    const { data } = await client.get<EvidenceDetail>(`/evidence/${id}`);
    return data;
  },

  async uploadEvidence(
    formData: FormData,
    onProgress?: (pct: number) => void
  ): Promise<EvidenceSummary> {
    const { data } = await client.post<EvidenceSummary>("/evidence/upload", formData, {
      headers: { "Content-Type": "multipart/form-data" },
      onUploadProgress: (e) => {
        if (onProgress && e.total) {
          onProgress(Math.round((e.loaded * 100) / e.total));
        }
      },
    });
    return data;
  },

  async verifyEvidence(id: number): Promise<IntegrityVerificationResult> {
    const { data } = await client.post<IntegrityVerificationResult>(`/evidence/${id}/verify`);
    return data;
  },

  async compareExternalFile(id: number, file: File): Promise<ExternalComparisonResult> {
    const fd = new FormData();
    fd.append("file", file);
    const { data } = await client.post<ExternalComparisonResult>(`/evidence/${id}/compare`, fd, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return data;
  },

  async analyseEvidence(id: number): Promise<{
    evidence: EvidenceSummary;
    findings: FindingItem[];
    extracted_metadata: Record<string, any> | null;
    analysis_artifacts: Record<string, any> | null;
  }> {
    const { data } = await client.post(`/evidence/${id}/analyse`);
    return data;
  },

  async reviewFinding(
    findingId: number,
    payload: { status: "Pending Review" | "Marked for Review" | "Dismissed" | "Confirmed"; comment?: string }
  ): Promise<FindingItem> {
    const { data } = await client.post<FindingItem>(`/findings/${findingId}/review`, payload);
    return data;
  },

  async addNote(evidenceId: number, content: string): Promise<InvestigatorNote> {
    const { data } = await client.post<InvestigatorNote>(`/evidence/${evidenceId}/notes`, { content });
    return data;
  },

  async listAuditLogs(params?: {
    search?: string;
    action?: string;
    evidence_code?: string;
    date_from?: string;
    date_to?: string;
  }): Promise<AuditEventItem[]> {
    const { data } = await client.get<AuditEventItem[]>("/audit-logs", { params });
    return data;
  },

  auditCsvUrl(params?: {
    search?: string;
    action?: string;
    evidence_code?: string;
    date_from?: string;
    date_to?: string;
  }): string {
    const qs = new URLSearchParams();
    qs.set("export", "csv");
    if (params?.search) qs.set("search", params.search);
    if (params?.action && params.action !== "all") qs.set("action", params.action);
    if (params?.evidence_code && params.evidence_code !== "all") qs.set("evidence_code", params.evidence_code);
    if (params?.date_from) qs.set("date_from", params.date_from);
    if (params?.date_to) qs.set("date_to", params.date_to);
    return `${API_BASE_URL}/audit-logs?${qs.toString()}`;
  },

  async generateReport(payload: {
    evidence_id: number;
    title?: string;
    investigator_remarks?: string;
  }): Promise<ReportItem> {
    const { data } = await client.post<ReportItem>("/reports/generate", payload);
    return data;
  },

  async listReports(): Promise<ReportItem[]> {
    const { data } = await client.get<ReportItem[]>("/reports");
    return data;
  },

  evidencePreviewUrl(id: number): string {
    return `${API_BASE_URL}/evidence/${id}/preview`;
  },

  artifactUrl(id: number, relPath: string): string {
    return `${API_BASE_URL}/evidence/${id}/artifacts/${relPath}`;
  },

  reportDownloadUrl(reportId: number): string {
    return `${API_BASE_URL}/reports/${reportId}/download`;
  },
};
