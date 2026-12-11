import { apiFetch } from './client'
import type { Page } from './personal'

/* ── AI 업무 비서 공통 타입 ─────────────────────────── */

export interface AssistantConversation {
  id: number
  workspace_id: number
  user_id: number
  title: string
  status: 'active' | 'archived'
  last_message_at: string | null
  created_at: string
  updated_at: string
}

/** 5단계-3 응답 메타데이터 — 의도·도구·근거 수치·출처의 구조화 정보 */
export interface AssistantMessageMeta {
  intent?: string
  intent_is_real_llm?: boolean
  prompt_version?: string
  tool_runs?: { run_id: number | null; tool_code: string; status: string; error_code?: string }[]
  period_labels?: string[]
  source_links?: { label: string; path: string }[]
  write_blocked?: boolean
  write_block_reason?: string
  proposal_id?: number
  proposal_status?: string
  proposal_version?: number
  answer_fallback?: boolean
  answer_is_real_llm?: boolean
  partial_tool_failure?: boolean
  dropped_tools?: string[]
}

export interface AssistantMessage {
  id: number
  conversation_id: number
  workspace_id: number
  role: 'user' | 'assistant' | 'system' | 'tool'
  content: string
  status: string
  meta_json?: AssistantMessageMeta | null
  provider: string | null
  model: string | null
  prompt_version: string | null
  input_tokens: number | null
  output_tokens: number | null
  processing_ms: number | null
  error_code: string | null
  created_at: string
}

export interface AssistantToolSpec {
  code: string
  name: string
  description: string
  domain: 'b2b' | 'b2c' | 'common' | string
  workspace_types: string[]
  module_code: string
  min_role: string
  input_schema: Record<string, unknown>
  output_schema: Record<string, unknown>
  max_rows: number
  timeout_seconds: number
}

export interface ToolResultEnvelope {
  tool_code: string
  domain: 'b2b' | 'b2c' | 'common' | string
  period: { from_date: string | null; to_date: string | null }
  queried_at: string
  filters: Record<string, unknown>
  currency: string
  data: Record<string, unknown>
  aggregation_basis: string
  total_count: number
  returned_count: number
  limited: boolean
  empty: boolean
  source_links: { label: string; path: string }[]
}

export interface AssistantToolRun {
  id: number
  conversation_id: number | null
  message_id: number | null
  workspace_id: number
  user_id: number
  tool_code: string
  input_json: Record<string, unknown>
  result_json: Record<string, unknown> | null
  status: string
  duration_ms: number | null
  error_code: string | null
  executed_at: string
}

export interface ToolExecuteResponse {
  run: AssistantToolRun
  result: ToolResultEnvelope
}

export interface AssistantProviderStatus {
  provider: string
  model: string
  available: boolean
  unavailable_reason: string | null
  prompt_version: string
  external_enabled: boolean
  monthly_budget_krw: number
  max_input_tokens: number
  max_output_tokens: number
  max_concurrent_jobs: number
  active_inferences: number
  waiting_inferences: number
  max_context_messages: number
  max_message_chars: number
}

function qs(params: Record<string, string | number | boolean | undefined>) {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== '') p.set(k, String(v))
  }
  const q = p.toString()
  return q ? `?${q}` : ''
}

/* ── Provider/도구 ─────────────────────────────────── */

export function getAssistantProviderStatus(): Promise<AssistantProviderStatus> {
  return apiFetch('/api/v1/assistant/provider/status')
}

export function listAssistantTools(): Promise<AssistantToolSpec[]> {
  return apiFetch('/api/v1/assistant/tools')
}

export function executeAssistantTool(body: {
  tool_code: string
  input?: Record<string, unknown>
  conversation_id?: number
  message_id?: number
}): Promise<ToolExecuteResponse> {
  return apiFetch('/api/v1/assistant/tools/execute', { method: 'POST', body: JSON.stringify(body) })
}

export function listAssistantToolRuns(params: { page?: number; size?: number; conversation_id?: number } = {}): Promise<Page<AssistantToolRun>> {
  return apiFetch(`/api/v1/assistant/tool-runs${qs({ page: params.page, size: params.size, conversation_id: params.conversation_id })}`)
}

/* ── 대화/메시지 ───────────────────────────────────── */

export function createAssistantConversation(body: { title?: string }): Promise<AssistantConversation> {
  return apiFetch('/api/v1/assistant/conversations', { method: 'POST', body: JSON.stringify(body) })
}

export function listAssistantConversations(params: { page?: number; size?: number; include_archived?: boolean } = {}): Promise<Page<AssistantConversation>> {
  return apiFetch(`/api/v1/assistant/conversations${qs({ page: params.page, size: params.size, include_archived: params.include_archived })}`)
}

export function updateAssistantConversation(id: number, body: { title?: string; status?: 'active' | 'archived' }): Promise<AssistantConversation> {
  return apiFetch(`/api/v1/assistant/conversations/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
}

export function archiveAssistantConversation(id: number): Promise<AssistantConversation> {
  return apiFetch(`/api/v1/assistant/conversations/${id}/archive`, { method: 'POST' })
}

export function addAssistantMessage(id: number, body: { content: string }): Promise<AssistantMessage> {
  return apiFetch(`/api/v1/assistant/conversations/${id}/messages`, { method: 'POST', body: JSON.stringify(body) })
}

export function listAssistantMessages(id: number, params: { page?: number; size?: number } = {}): Promise<Page<AssistantMessage>> {
  return apiFetch(`/api/v1/assistant/conversations/${id}/messages${qs({ page: params.page, size: params.size })}`)
}

/* ── 자연어 질의(5단계-3) ─────────────────────────── */

export interface AskResponse {
  user_message: AssistantMessage
  assistant_message: AssistantMessage
}

/** 자연어 질문 전송 — 서버가 실제 LLM 의도 분류·도구 선택·답변 생성을 비동기로 수행 */
export function askAssistantQuestion(id: number, body: { content: string }): Promise<AskResponse> {
  return apiFetch(`/api/v1/assistant/conversations/${id}/ask`, { method: 'POST', body: JSON.stringify(body) })
}

/** 실패·중단 응답 재시도 — 동일 질문으로 새 응답 생성 */
export function retryAssistantMessage(convId: number, messageId: number): Promise<AssistantMessage> {
  return apiFetch(`/api/v1/assistant/conversations/${convId}/messages/${messageId}/retry`, { method: 'POST' })
}

/* ── 5단계-4 업무 실행 제안·승인 ─────────────────────────── */

export interface ProposalValidation {
  status?: 'ok' | 'needs_info' | 'invalid'
  errors?: { field: string; code: string; message: string }[]
  confirmations?: { field: string; kind: string; label: string; message: string; candidates: { id: number; name: string; biz_no?: string | null; sku?: string | null }[] }[]
}

export interface ProposalPreview {
  kind?: string
  summary?: string
  effects?: string[]
  cautions?: string[]
  not_executed?: boolean
  amounts?: {
    lines?: { qty: number; unit_price: number; amount: number; product_name?: string; description?: string }[]
    supply_amount?: number
    tax_amount?: number
    total_amount?: number
  }
}

export interface AssistantProposal {
  id: number
  workspace_id: number
  conversation_id: number | null
  message_id: number | null
  requester_id: number
  approver_id: number | null
  action_type: string
  payload_json: Record<string, unknown>
  ai_extracted_json: Record<string, unknown> | null
  user_edited_json: Record<string, unknown> | null
  validation_json: ProposalValidation | null
  preview_json: ProposalPreview | null
  risk_level: string | null
  status: string
  version: number
  approval_hash: string | null
  approved_at: string | null
  rejected_at: string | null
  reject_reason: string | null
  cancelled_at: string | null
  expires_at: string | null
  last_editor_id: number | null
  last_edit_reason: string | null
  idempotency_key: string
  result_record_type: string | null
  result_record_id: number | null
  error_code: string | null
  error_detail: string | null
  created_at: string
  updated_at: string
}

export interface AssistantExecution {
  id: number
  pending_action_id: number
  workspace_id: number
  conversation_id: number | null
  message_id: number | null
  executor_id: number
  action_type: string
  approved_version: number
  approval_hash: string
  status: 'executing' | 'completed' | 'failed' | string
  idempotency_key: string
  started_at: string
  completed_at: string | null
  result_record_type: string | null
  result_record_id: number | null
  result_json: Record<string, unknown> | null
  link_path: string | null
  error_code: string | null
  error_detail: string | null
  retry_count: number
  created_at: string
  updated_at: string
}

export interface WriteToolSpec {
  code: string
  name: string
  description: string
  required_fields: string[]
  editable_fields: string[]
  risk_level: string
  module: string
}

export function listWriteTools(): Promise<WriteToolSpec[]> {
  return apiFetch('/api/v1/assistant/write-tools')
}

export function getProposal(id: number): Promise<AssistantProposal> {
  return apiFetch(`/api/v1/assistant/proposals/${id}`)
}

export function listProposals(params: { page?: number; size?: number; status?: string } = {}): Promise<Page<AssistantProposal>> {
  return apiFetch(`/api/v1/assistant/proposals${qs({ page: params.page, size: params.size, status: params.status })}`)
}

export function editProposal(id: number, body: { edits: Record<string, unknown>; expected_version: number; edit_reason?: string }): Promise<AssistantProposal> {
  return apiFetch(`/api/v1/assistant/proposals/${id}/edit`, { method: 'POST', body: JSON.stringify(body) })
}

export function approveProposal(id: number, body: { expected_version: number }): Promise<AssistantProposal> {
  return apiFetch(`/api/v1/assistant/proposals/${id}/approve`, { method: 'POST', body: JSON.stringify(body) })
}

export function rejectProposal(id: number, body: { reason?: string } = {}): Promise<AssistantProposal> {
  return apiFetch(`/api/v1/assistant/proposals/${id}/reject`, { method: 'POST', body: JSON.stringify(body) })
}

export function cancelProposal(id: number): Promise<AssistantProposal> {
  return apiFetch(`/api/v1/assistant/proposals/${id}/cancel`, { method: 'POST', body: JSON.stringify({}) })
}

/* ── 5단계-5 실제 업무 실행 ─────────────────────────── */

/** 승인된 제안 실제 실행 — 업무 데이터는 보내지 않고 승인 버전과 명시적 확인만 전송한다. */
export function executeProposal(id: number, body: { expected_version: number; confirm: true }, idempotencyKey: string): Promise<AssistantExecution> {
  return apiFetch(`/api/v1/assistant/proposals/${id}/execute`, {
    method: 'POST',
    headers: { 'Idempotency-Key': idempotencyKey },
    body: JSON.stringify(body),
  })
}

/** 실행 상태·결과 조회 — 네트워크 응답 유실 시 새 키 실행 전에 기존 결과를 먼저 확인한다. */
export function getProposalExecution(id: number): Promise<AssistantExecution> {
  return apiFetch(`/api/v1/assistant/proposals/${id}/execution`)
}
