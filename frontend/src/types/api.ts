// ── Projects ─────────────────────────────────────────────────────────────────

export interface ProjectListItem {
  id: string;
  name: string;
  document_count: number;
}

export interface ProjectListResponse {
  items: ProjectListItem[];
  total: number;
  page: number;
  page_size: number;
}

/** Returned by POST /projects */
export interface Project {
  id: string;
  owner_id: string;
  name: string;
  description?: string;
  created_at: string;
}

/** Returned by GET /projects/:id */
export interface ProjectDetail {
  id: string;
  name: string;
  document_count: number;
  active_rule_count: number;
  metadata: Record<string, unknown>;
}

// ── Documents ─────────────────────────────────────────────────────────────────

/** Returned by POST /documents/upload (202) */
export interface DocumentUploadResponse {
  document_id: string;
  version_id: string;
  version_number: number;
  status: string;
}

/** One row of GET /projects/:id/documents — the persisted manuscript list. */
export interface DocumentListItem {
  document_id: string;
  title: string;
  document_type: string;
  latest_version_id: string;
  latest_version_number: number;
  latest_version_status: string;
  created_at: string;
}

/** Returned by GET /projects/:id/documents */
export interface DocumentListResponse {
  items: DocumentListItem[];
  total: number;
}

// ── Rules ─────────────────────────────────────────────────────────────────────

export interface Rule {
  id: string;
  project_id: string;
  source_version_id?: string;
  rule_type: string;
  rule_key: string;
  rule_text: string;
  is_active: boolean;
  priority: number;
  chroma_chunk_id?: string;
  created_at: string;
  updated_at: string;
}

export interface RuleListResponse {
  items: Rule[];
  total: number;
}

export interface RuleCreatePayload {
  rule_key: string;
  rule_type: string;
  rule_text: string;
  priority?: number;
}

export interface RuleUpdatePayload {
  rule_key?: string;
  rule_type?: string;
  rule_text?: string;
  priority?: number;
  is_active?: boolean;
}

// ── Analysis / Reports ────────────────────────────────────────────────────────

/** Shape of each conflict card as emitted by the Gemini analysis LLM. */
export interface ConflictCard {
  severity: 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW';
  conflict_type:
    | 'DIRECT_CONTRADICTION'
    | 'LOGICAL_INCONSISTENCY'
    | 'ORPHANED_REFERENCE'
    | 'AMBIGUITY'
    | 'RETCON';
  rule_key: string;
  offending_passage: string;
  offending_location: string;
  explanation: string;
  suggested_fix: string;
  /** Server-computed: was offending_passage found in the draft? Absent on
   *  reports created before the check existed — treat as "not checked". */
  passage_verified?: boolean;
}

export interface ReportPayload {
  summary: string;
  conflicts: ConflictCard[];
  warnings: string[];
  suggestions: string[];
  rules_evaluated: number;
}

/** Returned by POST /analyze (202) */
export interface AnalysisSubmitResponse {
  report_id: string;
  status: string;
}

/** Returned by GET /analyze/:report_id */
export interface Report {
  report_id: string;
  // DB state machine: PENDING → RUNNING → COMPLETE | FAILED
  status: 'PENDING' | 'RUNNING' | 'COMPLETE' | 'FAILED';
  report?: ReportPayload;
  created_at: string;
  completed_at?: string;
}

export interface AnalysisRequest {
  project_id: string;
  document_id: string;
  version_id: string;
  analysis_mode?: string;
  top_k_rules?: number;
}

/** One row of GET /projects/:id/reports — the analysis history list. */
export interface ReportListItem {
  report_id: string;
  status: 'PENDING' | 'RUNNING' | 'COMPLETE' | 'FAILED';
  target_document_title: string | null;
  created_at: string;
}

/** Returned by GET /projects/:id/reports */
export interface ReportListResponse {
  items: ReportListItem[];
  total: number;
}
