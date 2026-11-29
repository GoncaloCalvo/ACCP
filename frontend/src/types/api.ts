// ── Projects ─────────────────────────────────────────────────────────────────

/** A project's newest analysis report, as summarized in GET /projects (MDD v1.11.0). */
export interface ProjectLastReport {
  report_id: string;
  status: 'PENDING' | 'RUNNING' | 'COMPLETE' | 'FAILED';
  document_title: string;
  /** null unless status is COMPLETE. */
  conflict_count: number | null;
  highest_severity: Severity | null;
  created_at: string;
}

export interface ProjectListItem {
  id: string;
  name: string;
  description: string | null;
  created_at: string;
  document_count: number;
  active_rule_count: number;
  last_report: ProjectLastReport | null;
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

/** Returned by GET /documents/:id/versions/:version_id/text */
export interface DocumentText {
  version_id: string;
  version_number: number;
  extracted_text: string | null;
  character_count: number;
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

export type Severity = 'CRITICAL' | 'HIGH' | 'MEDIUM' | 'LOW';

/** One conflict, as validated by app/schemas/report_payload.py (Conflict). */
export interface ConflictCard {
  severity: Severity;
  conflict_type:
    | 'DIRECT_CONTRADICTION'
    | 'LOGICAL_INCONSISTENCY'
    | 'ORPHANED_REFERENCE'
    | 'AMBIGUITY'
    | 'RETCON';
  rule_key: string | null;
  rule_text?: string | null;
  offending_passage: string;
  offending_location: string;
  explanation: string;
  suggested_fix: string;
  /** Server-computed: was offending_passage found in the draft? Absent on
   *  reports created before the check existed — treat as "not checked". */
  passage_verified?: boolean;
}

/** A quality issue that is not a rule violation (AnalysisWarning). */
export interface ReportWarning {
  severity: 'WARNING';
  conflict_type: string;
  description: string;
  offending_location?: string | null;
}

/** A proposed addition to the rule set (Suggestion). */
export interface ReportSuggestion {
  type: 'ENRICHMENT' | 'CLARIFICATION' | 'NEW_RULE';
  description: string;
}

export interface ReportPayload {
  summary: string;
  conflicts: ConflictCard[];
  warnings: ReportWarning[];
  suggestions: ReportSuggestion[];
  rules_evaluated: number;
  analysis_mode?: string;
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
  /** What was analyzed (MDD v1.10.0). */
  project_id: string;
  document_id: string;
  document_title: string;
  version_id: string;
  version_number: number;
  report?: ReportPayload | null;
  created_at: string;
  completed_at?: string | null;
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
