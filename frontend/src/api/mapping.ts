import { apiFetch } from './client'

/** 매핑 상태 — validated는 '기본 검증 통과'일 뿐 사용자 승인·업무 등록 완료가 아니다(4단계-5). */
export type MappingStatus = 'pending' | 'processing' | 'completed' | 'review' | 'failed' | 'validated'

export type MappingDirection = 'purchase' | 'sale' | 'unknown' | null

export interface MappingJob {
  id: number
  uploaded_file_id: number
  ai_analysis_id: number
  status: MappingStatus
  doc_type_code: string
  /** target_registry 허용 목록 코드 — 임의 테이블·SQL 지정 불가 */
  target_code: string | null
  direction: MappingDirection
  doc_type_version: number
  warnings: string[]
  errors: string[]
  duplicates: {
    level: 'none' | 'possible_duplicate' | 'confirmed_duplicate'
    matches: { type: string; id: number; level: string; reason: string }[]
    review_required: boolean
    summary: string
  }
  remap_of_id: number | null
  reused?: boolean
}

export interface MappedField {
  value: unknown
  source_field: string
  /** 문서 원문 값 — 정규화·매핑 값과 분리 보존 */
  original: unknown
  method?: string
}

export interface CandidateMatch {
  status: 'matched' | 'review' | 'not_found' | 'blocked' | 'select_required'
  method?: string
  matched: Record<string, unknown> | null
  candidates: Record<string, unknown>[]
  review_required: boolean
  reasons: string[]
}

export interface MappingDetail extends MappingJob {
  /** 업무 입력 후보 — 실제 업무 데이터가 아니며 등록 전 사용자 승인 필요 */
  mapped_data: Record<string, MappedField>
  candidates: {
    customer?: CandidateMatch
    products?: { extracted: Record<string, unknown>; match: CandidateMatch; product_id?: number }[]
    account?: CandidateMatch
    personal_category?: CandidateMatch
    expense_category?: CandidateMatch
    purchase?: CandidateMatch
  }
  validation: {
    amounts?: {
      valid: boolean
      errors: string[]
      warnings: string[]
      comparison: Record<string, { extracted: number; server: number; diff: number }>
    }
  }
}

export interface MappingTarget {
  code: string
  label: string
  doc_types: string[]
  module: string
  supported: boolean
  unsupported_reason: string | null
  input_fields: Record<string, { type: string; required: boolean }>
}

export interface DocumentTypeConfig {
  id: number
  code: string
  name: string
  workspace_types: string[]
  target_candidates: string[]
  required_fields: string[]
  optional_fields: string[]
  is_system: boolean
  is_active: boolean
  version: number
}

export function requestMapping(analysisId: number, force = false) {
  return apiFetch<MappingJob>(`/api/v1/mapping/analyses/${analysisId}${force ? '?force=true' : ''}`, {
    method: 'POST',
  })
}

export function listMappingJobs(params?: { page?: number; size?: number; status?: MappingStatus }) {
  const qs = new URLSearchParams()
  if (params?.page) qs.set('page', String(params.page))
  if (params?.size) qs.set('size', String(params.size))
  if (params?.status) qs.set('status', params.status)
  const suffix = qs.toString() ? `?${qs}` : ''
  return apiFetch<{ items: MappingJob[]; total: number; page: number; size: number }>(`/api/v1/mapping/jobs${suffix}`)
}

export function getMappingJob(jobId: number) {
  return apiFetch<MappingDetail>(`/api/v1/mapping/jobs/${jobId}`)
}

export function listMappingTargets() {
  return apiFetch<MappingTarget[]>('/api/v1/mapping/targets')
}

export function listDocumentTypes() {
  return apiFetch<DocumentTypeConfig[]>('/api/v1/mapping/document-types')
}

export function getMappingCandidates(jobId: number, kind: string) {
  return apiFetch<{ kind: string; data: unknown }>(`/api/v1/mapping/jobs/${jobId}/candidates/${kind}`)
}
