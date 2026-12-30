export interface HealthResponse {
  status: string;
  app_name: string;
  environment: string;
  investigator: string;
  investigator_role: string;
  max_upload_mb: number;
  encryption_key_id: string;
  ai_model_status: string;
  timestamp_utc: string;
}

export interface CaseItem {
  id: number;
  case_code: string;
  name: string;
  description: string | null;
  lead_investigator: string;
  status: string;
  created_at: string;
  evidence_count: number;
}

export interface EvidenceSummary {
  id: number;
  evidence_code: string;
  case_id: number;
  case_code: string;
  case_name: string;
  original_filename: string;
  description: string | null;
  source: string;
  investigator_name: string;
  file_size_bytes: number;
  detected_mime: string;
  file_extension: string;
  evidence_type: "image" | "video" | "document";
  sha256_hash: string;
  encryption_algorithm: string;
  encryption_key_id: string;
  is_duplicate_in_case: boolean;
  duplicate_of_code: string | null;
  integrity_status: "Verified" | "Alert" | "Unverified";
  last_verified_at: string | null;
  last_verification_message: string | null;
  analysis_status: "Pending" | "Running" | "Completed" | "Failed" | "Blocked";
  last_analysed_at: string | null;
  uploaded_at: string;
  findings_count: number;
  high_severity_count: number;
  pending_reviews_count: number;
}

export interface InvestigatorNote {
  id: number;
  evidence_id: number;
  investigator_name: string;
  content: string;
  created_at: string;
  updated_at: string;
}

export interface AnalysisJob {
  id: number;
  job_code: string;
  evidence_id: number;
  engine_name: string;
  status: string;
  progress_percent: number;
  summary: string | null;
  error_message: string | null;
  parameters: Record<string, unknown> | null;
  started_at: string;
  completed_at: string | null;
}

export interface FindingItem {
  id: number;
  finding_code: string;
  evidence_id: number;
  evidence_code: string | null;
  analysis_job_id: number | null;
  analysis_method: string;
  finding_source_type: string;
  category: string;
  observation: string;
  location: string | null;
  severity: "Informational" | "Low" | "Medium" | "High";
  explanation: string;
  known_limitations: string;
  recommended_action: string;
  review_status: "Pending Review" | "Marked for Review" | "Dismissed" | "Confirmed";
  reviewed_by: string | null;
  review_comment: string | null;
  reviewed_at: string | null;
  created_at: string;
}

export interface EvidenceDetail extends EvidenceSummary {
  encryption_nonce_hex: string;
  extracted_metadata: Record<string, any> | null;
  analysis_artifacts: Record<string, any> | null;
  notes: InvestigatorNote[];
  latest_job: AnalysisJob | null;
  findings: FindingItem[];
}

export interface IntegrityVerificationResult {
  evidence_id: number;
  evidence_code: string;
  integrity_status: string;
  match: boolean;
  stored_sha256: string;
  recalculated_sha256: string | null;
  encryption_authenticated: boolean;
  message: string;
  verified_at: string;
}

export interface ExternalComparisonResult {
  evidence_id: number;
  evidence_code: string;
  external_filename: string;
  external_file_size_bytes: number;
  stored_sha256: string;
  external_sha256: string;
  match: boolean;
  message: string;
  compared_at: string;
}

export interface AuditEventItem {
  id: number;
  event_code: string;
  evidence_code: string | null;
  case_code: string | null;
  investigator: string;
  action: string;
  outcome: string;
  details: string | null;
  timestamp_utc: string;
}

export interface ReportItem {
  id: number;
  report_code: string;
  evidence_id: number;
  evidence_code: string;
  case_name: string;
  original_filename: string;
  title: string;
  generated_by: string;
  file_size_bytes: number;
  sha256_hash: string;
  investigator_remarks: string | null;
  generated_at: string;
}

export interface DashboardStats {
  total_evidence: number;
  analysed_evidence: number;
  integrity_alerts: number;
  pending_reviews: number;
  total_cases: number;
  total_reports: number;
  evidence_distribution: { name: string; type: string; value: number; color: string }[];
  activity_series: { date: string; uploads: number; analyses: number; events: number }[];
  recent_evidence: EvidenceSummary[];
  recent_audit: AuditEventItem[];
}
