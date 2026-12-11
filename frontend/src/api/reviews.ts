import { apiFetch } from './client'

/** 검토 상태 — validated는 검증 통과일 뿐 승인이 아니며, approved도 등록 완료가 아니다.
 *  실제 업무 반영은 registered 상태에서만 발생한다. */
export type ReviewStatus =
  | 'pending'        // 검토 대기
  | 'validated'      // 검증 통과(승인 가능)
  | 'needs_edit'     // 수정 필요(검증 오류·검토 사유)
  | 'approved'       // 승인 완료(등록 전)
  | 'rejected'       // 반려
  | 'registering'    // 등록 처리 중
  | 'registered'     // 등록 완료 — 실제 업무 데이터 반영됨
  | 'register_failed'// 등록 실패(재시도 가능)
  | 'cancelled'      // 취소

export interface EditHistoryEntry {
  field: string
  before: unknown
  after: unknown
  user_id: number
  at: string
  reason: string | null
}

export interface ReviewJob {
  id: number
  workspace_id: number
  status: ReviewStatus
  doc_type_code: string
  target_code: string | null
  direction: 'purchase' | 'sale' | 'unknown' | null
  uploaded_file_id: number
  ai_analysis_id: number
  mapping_job_id: number
  /** 낙관적 잠금 버전 — 수정·승인·등록 시 현재 버전과 일치해야 한다 */
  version: number
  edited_data: Record<string, unknown>
  validation: { fatal?: boolean; errors: string[]; warnings: string[]; validated_at?: string }
  warnings: string[]
  edit_history: EditHistoryEntry[]
  approved_version: number | null
  approver_id: number | null
  approved_at: string | null
  reject_reason: string | null
  registered_record_type: string | null
  registered_record_id: number | null
  registered_at: string | null
  registered_payload: Record<string, unknown> | null
  register_error_code: string | null
  register_error_detail: string | null
  register_attempts: number
  created_at: string | null
  updated_at: string | null
  reused?: boolean
}

/** 등록 영향 미리보기 — 읽기 전용, 실제 업무 상태를 변경하지 않는다 */
export interface ImpactPreview {
  target_code: string | null
  impacts: string[]
  note: string
  is_registration: false
}

export interface ReviewDetail extends ReviewJob {
  source: {
    file_name: string | null
    file_id: number
    ocr_job_id: number | null
    extracted_fields: Record<string, unknown>
    mapping_result: Record<string, unknown>
    original_mapping_errors: string[]
  }
  impact_preview: ImpactPreview
}

export interface RegistrationResult {
  review_id: number
  status: ReviewStatus
  target_code: string | null
  registered_record_type: string | null
  registered_record_id: number | null
  registered_at: string | null
  registered_payload: Record<string, unknown> | null
  register_error_code: string | null
  register_error_detail: string | null
  evidence: {
    file_id: number
    ai_analysis_id: number
    mapping_job_id: number
    approved_version: number | null
  }
}

export const reviewsApi = {
  request: (mappingId: number) =>
    apiFetch<ReviewJob>('/api/v1/reviews', { method: 'POST', body: JSON.stringify({ mapping_id: mappingId }) }),
  list: (params?: { status?: ReviewStatus; page?: number; size?: number }) =>
    apiFetch<{ items: ReviewJob[]; total: number; page: number; size: number }>(
      `/api/v1/reviews${params ? '?' + new URLSearchParams(Object.entries(params).filter(([, v]) => v != null).map(([k, v]) => [k, String(v)])).toString() : ''}`),
  get: (id: number) => apiFetch<ReviewDetail>(`/api/v1/reviews/${id}`),
  preview: (id: number) => apiFetch<ImpactPreview>(`/api/v1/reviews/${id}/preview`),
  edit: (id: number, edits: Record<string, unknown>, version: number, reason?: string) =>
    apiFetch<ReviewJob>(`/api/v1/reviews/${id}`, { method: 'PATCH', body: JSON.stringify({ edits, version, reason }) }),
  revalidate: (id: number) =>
    apiFetch<ReviewJob>(`/api/v1/reviews/${id}/revalidate`, { method: 'POST' }),
  approve: (id: number, version: number) =>
    apiFetch<ReviewJob>(`/api/v1/reviews/${id}/approve`, { method: 'POST', body: JSON.stringify({ version }) }),
  reject: (id: number, reason: string) =>
    apiFetch<ReviewJob>(`/api/v1/reviews/${id}/reject`, { method: 'POST', body: JSON.stringify({ reason }) }),
  reopen: (id: number) =>
    apiFetch<ReviewJob>(`/api/v1/reviews/${id}/reopen`, { method: 'POST' }),
  /** 등록 — 승인과 분리된 명시적 단계. Idempotency-Key로 응답 유실 재시도 안전 */
  register: (id: number, version: number, idempotencyKey?: string) =>
    apiFetch<ReviewJob>(`/api/v1/reviews/${id}/register`, {
      method: 'POST',
      body: JSON.stringify({ version }),
      headers: idempotencyKey ? { 'Idempotency-Key': idempotencyKey } : undefined,
    }),
  registration: (id: number) => apiFetch<RegistrationResult>(`/api/v1/reviews/${id}/registration`),
}

/** 등록 성공 후 무효화할 react-query 캐시 키 — 실제 화면의 queryKey 접두사와 일치시킨다.
 * 홈은 [String(wsId), ...] 형태이므로 별도로 [String(wsId)]를 무효화해야 한다. */
export function invalidateKeysForTarget(targetCode: string | null, wsId?: number): string[][] {
  const workspaceHome = wsId ? [[String(wsId)]] : []
  switch (targetCode) {
    case 'b2b_expense': return [['expenses'], ['expense-summary'], ...workspaceHome]
    case 'b2b_purchase_draft': return [['purchases'], ...workspaceHome]
    case 'b2b_sale_quote_draft': return [['sales'], ['receivables'], ...workspaceHome]
    case 'b2b_purchase_receipt_candidate': return [['purchases'], ['inventory'], ['products'], ...workspaceHome]
    case 'b2c_transaction': return [['personal-transactions'], ['personal-accounts'], ['personal-analytics'], ...workspaceHome]
    case 'b2c_document': return [['personal-documents'], ...workspaceHome]
    default: return workspaceHome
  }
}
