import type { ModelCall } from './ModelUsageDetails'
export type CompatibilityStatus = 'PASSED' | 'MISSING' | 'NON_COMPLIANT' | 'MANUAL_REVIEW' | 'NOT_APPLICABLE' | 'NOT_CHECKED'
export interface VerificationChecklistEntry { id:string;standard:string;clause:string;title:string;category:string;applicability:string;applicability_reason:string;status:string;verification_method:string;automation_coverage:string;automation_gap:boolean;manual_review_required:boolean;external_evidence_required:boolean;automation_limit:string;review_steps:string[];evidence_required:string;review_owner:string;acceptance_criteria:string;source_pages:number[];source_url:string;automated_subcheck_count:number;failed_subcheck_count:number;tested_methods:string[];clause_conformity_verified:boolean }
export interface VerificationChecklist { entries:VerificationChecklistEntry[];summary:Record<string,number>;status_summary:Record<string,number>;entry_count:number;automation_gap_count:number;manual_review_count:number;external_evidence_count:number;reference_count:number;all_catalogued_website_clauses_have_procedure:boolean;scope:string;complete_compliance_verified:boolean }
export interface CompatibilityFinding { viewport?:string; elements?:Record<string,unknown>[]; evidence_kind?:string; applicability:string; applicability_reason:string; id:string; standard:string; clause:string; page:string; category:string; title:string; status:CompatibilityStatus; expected:string; observed:string; suggestion:string; method:string; source_url:string; source_pages:number[]; requirement_text:string; scope:string }
export interface CompatibilityAction { id:string;title:string;category:string;status:string;pages:string[];viewports:string[];references:string[];observed:string;correction:string;instructions:string[];feedback:string;location:string;source_links:{label:string;url:string}[];resolution_note?:string }
export interface CompatibilityActionPlan { issues:CompatibilityAction[];resolved_issues:CompatibilityAction[];detected_problem_count:number;ui_fix_count:number;information_issue_count:number;source_fingerprint:string;review_queues:Record<string,{id:string;title:string;standard:string;clause:string;action:string;evidence:string;owner:string;limitation:string;source_url:string;observed_candidates?:{page:string;viewport:string;check:string;observed:string;action:string;elements:Record<string,unknown>[]}[]}[]> }
export interface CompatibilityReport { action_plan:CompatibilityActionPlan; verification_checklist:VerificationChecklist; issue_groups:{standard:string;clause:string;title:string;viewport:string;pages:string[];example:string;suggestion:string;elements:Record<string,unknown>[]}[]; measurement_issue_count:number; rendered_validation:{status:string;engine?:string;checked_at?:string;page_viewports_tested:number;expected_page_viewports:number;error?:string;scope?:string}; website_scope:boolean; excluded_rules:{standard:string;clause:string;title:string;reason:string;source_url:string}[]; clause_summaries:Record<string,Record<string,number>>; priority_review:CompatibilityFinding[]; runtime_validation_executed:boolean; source_fingerprint:string; basis:string; catalog_version:string; summaries:Record<string,Partial<Record<CompatibilityStatus,number>>>; findings:CompatibilityFinding[]; page_count:number; inspected_page_count:number; legacy_findings:{page:string;check:string;status:string;note?:string}[] }
export type SrsAnalysisProgress = { status: 'pending' | 'running' | 'failed' | 'completed'; total_chunks: number; completed_chunks: number; current_chunk: number | null; message?: string | null; error?: string | null; updated_at?: string | null }
export type SrsExtraction = { extracted_text: string; analysis_id: string; requirements?: string; analysis_progress?: SrsAnalysisProgress; extraction_report: { characters: number; chunk_count: number; analyzed_chunks?: number; warnings: string[]; sections: {source: string; method: string; characters: number}[]; truncated: boolean; coverage_status: string } }
export type UIMode = 'STANDARD' | 'DBIM'
export type RunStatus = 'QUEUED' | 'ANALYZING_REQUIREMENTS' | 'RETRIEVING_KNOWLEDGE' | 'PLANNING' | 'GENERATING' | 'BUILDING' | 'RENDERING' | 'REVIEWING' | 'CORRECTING' | 'WAITING_FOR_APPROVAL' | 'PACKAGING' | 'COMPLETED' | 'FAILED' | 'FAILED_REVIEW'

export interface Project {
  identity?: Record<string,string>
  id: string
  name: string
  description: string
  requirements: string
  source_extraction_id?: string | null
  ui_technology: 'HTML' | 'REACT'
  ui_mode: UIMode
  codebase_enabled?: boolean
  project_framework?: string
  codebase_profile_status?: string
  codebase_file_count?: number
  codebase_template_count?: number
  codebase_page_example_count?: number
  codebase_form_example_count?: number
  detected_framework?: string | null
  dbim_rule_set_version?: string | null
  knowledge_base_id?: string | null
  portal_url?: string | null
  portal_username?: string | null
  portal_password_configured?: boolean
  portal_inspected_at?: string | null
  portal_profile_status?: string
  created_at: string
}

export type ProjectWrite = Omit<Project, 'id' | 'created_at' | 'portal_password_configured' | 'portal_inspected_at' | 'portal_profile_status' | 'codebase_profile_status' | 'codebase_file_count' | 'codebase_template_count' | 'codebase_page_example_count' | 'codebase_form_example_count' | 'detected_framework'> & { portal_password?: string; clear_portal_password?: boolean }

export interface Run {
  id: string
  project_id: string
  ui_technology: 'HTML' | 'REACT'
  ui_mode: UIMode
  status: RunStatus
  state: Record<string, unknown>
  correction_attempt: number
  max_correction_attempts: number
  created_at: string
}

export interface RunEvent {
  id: number
  step_id: string
  status: string
  message: string
  details: Record<string, unknown>
  created_at: string
}

export interface ClarificationReview {
  revision:string;can_resume:boolean;policy:string
  items:{id:string;message:string;action:string;source_quote:string;routes:string[];required:boolean}[]
  answers:Record<string,{answer:string;kind?:'CLARIFICATION'|'APPROVED_CONTENT';asset_ids:string[];actor:string;submitted_at:string;status:string}>
  history:{item_id:string;question:string;answer:string;actor:string;submitted_at:string}[]
  assets:{id:string;filename:string;category:string}[]
}

export interface RuleSet {
  id: string
  name: string
  versions: { id: string; version: string; enabled: boolean; rules: Record<string, unknown>[] }[]
}

export interface KnowledgeBase {
  id: string
  name: string
  scope: string
}

export interface AgentPromptVersion {
  version: number
  format: 'text' | 'markdown'
  content: string
  created_at?: string
}

export interface AgentNode {
  id: string
  key: string
  name: string
  description: string
  parent_id: string | null
  enabled: boolean
  is_master: boolean
  configurable: boolean
  sort_order: number
  updated_at: string
  prompt: AgentPromptVersion | null
  prompt_versions: AgentPromptVersion[]
  children: AgentNode[]
}

export interface LLMConfiguration {
  provider: string
  api_base_url: string
  model: string
  model_routes: Record<string, string>
  api_version: string
  api_key_configured: boolean
  updated_at: string | null
}

export interface LLMProvider {
  id: string
  name: string
  protocol: string
  api_base_url: string
  model: string
  api_version?: string
}

export type AssetCategory = 'logo' | 'banner' | 'font' | 'color-palette' | 'icon' | 'illustration' | 'persona' | 'emblem' | 'reference' | 'other'
export interface AssetSuggestion { index: number; category: AssetCategory; reason: string }

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/v1${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!response.ok) {
    const payload = await response.json().catch(() => ({}))
    throw new Error(payload.detail ?? `Request failed (${response.status})`)
  }
  return response.json() as Promise<T>
}

export const api = {
  runs: () => request<Run[]>('/runs'),
  validateWebsite: (runId: string) => request<Run>(`/runs/${runId}/validate-website`,{method:'POST',body:'{}'}),
  compatibility: (runId: string) => request<CompatibilityReport>(`/runs/${runId}/compatibility`),
  preview: (runId: string) => request<{ready: boolean; partial?: boolean; completed_screens?: number; total_screens?: number; updated_at?: string; status?: string; pages: {title: string; route: string; preview_path: string; states?: {name: string; key: string}[]}[]; technology?: string; validation?: string; errors?: string[]; findings: {page: string; check: string; status: string}[]; assets?: {filename: string; category: string; origin: string; role?: string; used_in_source: boolean; source_url?: string}[]}>(`/runs/${runId}/preview`),
  feedbackOptions: (runId: string) => request<{palettes: Record<string,string[]>; primary: string; secondary: string; source: string; parent_run_id?: string; revision_number: number}>(`/runs/${runId}/feedback-options`),
  submitFeedback: (runId: string, payload: {feedback: string; routes: string[] | null; colors?: {primary: string; secondary: string}}) => request<Run>(`/runs/${runId}/feedback`, {method: 'POST', body: JSON.stringify(payload)}),
  projects: () => request<Project[]>('/projects'),
  project: (projectId: string) => request<Project>(`/projects/${projectId}`),
  createProject: (payload: ProjectWrite) => request<Project>('/projects', { method: 'POST', body: JSON.stringify(payload) }),
  updateProject: (projectId: string, payload: Partial<ProjectWrite>) => request<Project>(`/projects/${projectId}`, { method: 'PUT', body: JSON.stringify(payload) }),
  uploadCodebase: async (projectId: string, file: File) => {
    const formData = new FormData(); formData.append('file', file)
    const response = await fetch(`/api/v1/projects/${projectId}/codebase`, { method: 'POST', body: formData })
    if (!response.ok) { const payload = await response.json().catch(() => ({})); throw new Error(payload.detail ?? `Unable to inspect project ZIP (${response.status})`) }
    return response.json() as Promise<{status:string;framework:string;detected_frameworks:{id:string;name:string; evidence:string}[];file_count:number;context_file_count:number;asset_count:number;page_template_count:number;page_example_count:number;form_example_count:number;page_examples:{path:string;page_type:string;form_count:number;control_count:number;headings:string[];field_labels:string[];fields:Record<string,string|boolean>[];actions:string[];table_headers:string[];layout_includes:string[];css_classes:string[]}[];inspection_policy:string}>
  },
  inspectPortal: (projectId: string) => request<{status:string;pages_inspected:number;assets_found:number;profile:Record<string,unknown>}>(`/projects/${projectId}/inspect-portal`, { method: 'POST', body: '{}' }),
  extractSrs: async (file: File): Promise<SrsExtraction> => {
    const formData = new FormData(); formData.append('file', file)
    const response = await fetch('/api/v1/projects/extract-srs', {method: 'POST', body: formData})
    if (!response.ok) { const payload = await response.json().catch(() => ({})); throw new Error(payload.detail ?? 'SRS extraction failed') }
    return response.json()
  },
  srsExtraction: (analysisId: string) => request<SrsExtraction>(`/projects/srs-extractions/${analysisId}`),
  srsAnalysisProgress: (analysisId: string) => request<SrsAnalysisProgress>(`/projects/srs-extractions/${analysisId}/progress`),
  analyzeSrs: async (analysisId: string, currentRequirements: string): Promise<SrsExtraction & { requirements: string }> => {
    const formData = new FormData()
    formData.append('analysis_id', analysisId)
    formData.append('current_requirements', currentRequirements)
    const response = await fetch('/api/v1/projects/analyze-srs', { method: 'POST', body: formData })
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      throw new Error(payload.detail ?? `SRS analysis failed (${response.status})`)
    }
    return response.json() as Promise<SrsExtraction & { requirements: string }>
  },
  classifyAssets: (files: File[]) => request<{ assets: AssetSuggestion[] }>('/projects/classify-assets', {
    method: 'POST',
    body: JSON.stringify(files.map((file) => ({ filename: file.name, content_type: file.type, size_bytes: file.size }))),
  }),
  uploadAsset: async (projectId: string, file: File, category: AssetCategory) => {
    const formData = new FormData()
    formData.append('file', file)
    formData.append('asset_category', category)
    const response = await fetch(`/api/v1/projects/${projectId}/assets`, { method: 'POST', body: formData })
    if (!response.ok) {
      const payload = await response.json().catch(() => ({}))
      throw new Error(payload.detail ?? `Unable to upload ${file.name} (${response.status})`)
    }
    return response.json() as Promise<{ id: string; filename: string; category: AssetCategory }>
  },
  createRun: (projectId: string, continueFromRunId?: string) => request<Run>(`/projects/${projectId}/runs`, { method: 'POST', ...(continueFromRunId ? { body: JSON.stringify({ continue_from_run_id: continueFromRunId }) } : {}) }),
  retryRun: (runId: string) => request<Run>(`/runs/${runId}/retry`, { method: 'POST' }),
  run: (runId: string) => request<Run>(`/runs/${runId}`),
  executionControl: (runId:string) => request<{recoverable:boolean;cancel_requested:boolean;run_status:string;ledger:{status?:string;requests?:number;tokens_reported?:number;tokens_reserved?:number;prompt_tokens?:number;completion_tokens?:number;model_calls?:ModelCall[];limits?:{requests:number|null;tokens:number|null;seconds:number|null}}}>(`/runs/${runId}/control`),
  stopRun: (runId:string) => request<{status:string}>(`/runs/${runId}/stop`,{method:'POST'}),
  recoverRun: (runId:string) => request<{status:string}>(`/runs/${runId}/recover`,{method:'POST'}),
  clarifications: (runId:string) => request<ClarificationReview>(`/runs/${runId}/clarifications`),
  saveClarifications: (runId:string,revision:string,answers:{item_id:string;answer:string;kind?:'CLARIFICATION'|'APPROVED_CONTENT';asset_ids:string[]}[]) => request<Run>(`/runs/${runId}/clarifications`,{method:'POST',body:JSON.stringify({revision,answers})}),
  resumeReview: (runId:string,revision:string) => request<Run>(`/runs/${runId}/resume-review`,{method:'POST',body:JSON.stringify({revision})}),
  events: (runId: string) => request<RunEvent[]>(`/runs/${runId}/events`),
  artifacts: (runId: string) => request<{ id: string; path: string; checksum: string; size_bytes: number }[]>(`/runs/${runId}/artifacts`),
  artifactContent: (artifactId: string) => fetch(`/api/v1/artifacts/${artifactId}/content`).then(async (response) => {
    if (!response.ok) throw new Error('Unable to read artifact source')
    return response.text()
  }),
  ruleSets: () => request<RuleSet[]>('/rule-sets'),
  knowledgeBases: () => request<KnowledgeBase[]>('/knowledge-bases'),
  llmConfiguration: () => request<LLMConfiguration>('/settings/llm'),
  llmProviders: () => request<LLMProvider[]>('/settings/llm/providers'),
  llmModels: () => request<{ id: string; name: string; context_size: number | null; input_modalities:string[]; output_modalities:string[]; supports_vision:boolean|null; max_output_tokens:number|null }[]>('/settings/llm/models'),
  tokenPolicy: () => request<{run_token_limit:number|null;run_request_limit:number|null}>('/settings/llm/token-policy'),
  updateTokenPolicy: (payload:{run_token_limit:number|null;run_request_limit:number|null}) => request<{run_token_limit:number|null;run_request_limit:number|null}>('/settings/llm/token-policy', {method:'PUT',body:JSON.stringify(payload)}),
  updateLLMConfiguration: (payload: { provider: string; api_base_url: string; model: string; api_version: string; model_routes?: Record<string, string>; api_key?: string; clear_api_key?: boolean }) => request<LLMConfiguration>('/settings/llm', { method: 'PUT', body: JSON.stringify(payload) }),
  testLLMConnection: () => request<{ status: string; model: string }>('/settings/llm/test', { method: 'POST' }),
  approve: (runId: string) => request<{ status: string }>(`/runs/${runId}/approve`, { method: 'POST', body: JSON.stringify({}) }),
  agents: () => request<AgentNode[]>('/agents'),
  updateAgent: (agentId: string, payload: { name: string; description: string; enabled: boolean; prompt_content?: string; prompt_format: 'text' | 'markdown' }) => request<AgentNode>(`/agents/${agentId}`, { method: 'PUT', body: JSON.stringify(payload) }),
  createAgent: (payload: { key: string; name: string; description: string; parent_id: string; enabled: boolean; prompt_content: string; prompt_format: 'text' | 'markdown' }) => request<AgentNode>('/agents', { method: 'POST', body: JSON.stringify(payload) }),
}



