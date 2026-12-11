import { apiFetch } from './client'

/** AI 분석 상태 — review는 처리가 끝났지만 사용자 검토가 필요한 종료 상태다. */
export type AnalysisStatus = 'pending' | 'processing' | 'completed' | 'review' | 'failed'

export type DocumentType =
  | 'receipt'
  | 'purchase_order'
  | 'statement'
  | 'quote'
  | 'tax_invoice'
  | 'receiving_report'
  | 'contract'
  | 'general'
  | 'unknown'

export interface AnalysisJob {
  id: number
  uploaded_file_id: number
  ocr_job_id: number
  status: AnalysisStatus
  provider: string
  model: string
  model_version: string
  prompt_version: string
  schema_version: string
  /** rules/mock은 항상 false — 실제 LLM 추론과 구분한다 */
  is_real_llm: boolean
  doc_type: DocumentType | null
  doc_type_candidates: DocumentType[]
  needs_review: boolean
  review_reason: string | null
  warnings: string[]
  error_code: string | null
  error_detail: string | null
  retry_count: number
  elapsed_ms: number | null
  created_at: string | null
  finished_at: string | null
  reused?: boolean
}

export interface AnalysisExtracted {
  business_number: string | null
  doc_date: string | null
  doc_number: string | null
  vendor_name: string | null
  customer_name: string | null
  currency: string | null
  supply_amount: number | null
  tax_amount: number | null
  total_amount: number | null
  items: Array<{
    name: string | null
    unit: string | null
    quantity: number | null
    unit_price: number | null
    amount: number | null
  }> | null
}

export interface AnalysisEvidenceEntry {
  raw?: string
  normalized?: boolean
  verified?: boolean
  unverified?: boolean
  warning?: string
  [key: string]: unknown
}

export interface AnalysisResult {
  id: number
  status: AnalysisStatus
  doc_type: DocumentType | null
  doc_type_candidates: DocumentType[]
  extracted: AnalysisExtracted
  evidence: Record<string, AnalysisEvidenceEntry>
  warnings: string[]
  needs_review: boolean
  review_reason: string | null
  input_tokens: number | null
  output_tokens: number | null
  /** 실제 비용과 추정 비용은 cost_estimated로 구분한다 */
  cost_krw: number | null
  cost_estimated: boolean
  is_real_llm: boolean
}

export interface AnalysisJobPage {
  items: AnalysisJob[]
  total: number
  page: number
  size: number
}

export interface ProviderStatus {
  provider: string
  model: string
  model_version: string
  available: boolean
  unavailable_reason: string | null
  is_real_llm: boolean
  external_enabled: boolean
  monthly_budget_krw: number
  max_input_tokens: number
  max_output_tokens: number
  prompt_version: string
  schema_version: string
}

/** OCR 결과에 대한 분석 요청 — 202 비동기. 동일 분석 키 완료 결과가 있으면 reused=true */
export function requestAnalysis(ocrJobId: number): Promise<AnalysisJob> {
  return apiFetch<AnalysisJob>(`/api/v1/analysis/ocr-jobs/${ocrJobId}`, { method: 'POST' })
}

export function listAnalysisJobs(params?: {
  page?: number
  size?: number
  status?: AnalysisStatus
  doc_type?: DocumentType
}): Promise<AnalysisJobPage> {
  const qs = new URLSearchParams()
  if (params?.page) qs.set('page', String(params.page))
  if (params?.size) qs.set('size', String(params.size))
  if (params?.status) qs.set('status', params.status)
  if (params?.doc_type) qs.set('doc_type', params.doc_type)
  const suffix = qs.toString() ? `?${qs}` : ''
  return apiFetch<AnalysisJobPage>(`/api/v1/analysis/jobs${suffix}`)
}

export function getAnalysisJob(analysisId: number): Promise<AnalysisJob> {
  return apiFetch<AnalysisJob>(`/api/v1/analysis/jobs/${analysisId}`)
}

export function getAnalysisResult(analysisId: number): Promise<AnalysisResult> {
  return apiFetch<AnalysisResult>(`/api/v1/analysis/jobs/${analysisId}/result`)
}

export function retryAnalysisJob(analysisId: number): Promise<AnalysisJob> {
  return apiFetch<AnalysisJob>(`/api/v1/analysis/jobs/${analysisId}/retry`, { method: 'POST' })
}

export function getAnalysisProviderStatus(): Promise<ProviderStatus> {
  return apiFetch<ProviderStatus>('/api/v1/analysis/provider/status')
}
