import { apiFetch } from './client'

/** OCR 작업 상태 — pending/processing/completed/partial/failed */
export type OcrStatus = 'pending' | 'processing' | 'completed' | 'partial' | 'failed'

export interface OcrPage {
  page: number
  method: 'ocr' | 'pdf_text'
  text: string
  char_count: number
  /** 직접 추출(pdf_text)은 null — 실제 정답률이 아닌 엔진 추정치 */
  confidence: number | null
  warning: string | null
  error: string | null
  elapsed_ms: number
  /** 시계 방향 보정 각도. 원본 파일은 변경하지 않고 OCR 입력 이미지만 메모리에서 회전한다 */
  rotation_applied?: number
  rotation_method?: 'osd' | 'fallback_compare' | null
  rotation_confidence?: number | null
  original_confidence?: number | null
  rotation_candidates?: Array<{ angle: number; confidence: number | null; char_count: number; method: string }>
}

export interface OcrJob {
  id: number
  uploaded_file_id: number
  status: OcrStatus
  engine: string | null
  engine_version: string | null
  languages: string
  total_pages: number | null
  processed_pages: number
  confidence: number | null
  warnings: string[]
  error_code: string | null
  error_detail: string | null
  retry_count: number
  elapsed_ms: number | null
  created_at: string | null
  finished_at: string | null
  reused?: boolean
  full_text?: string | null
  pages?: OcrPage[]
}

export interface OcrJobPage {
  items: OcrJob[]
  total: number
  page: number
  size: number
}

/** OCR 처리 요청 — 202 비동기. 동일 설정 완료 결과가 있으면 reused=true로 즉시 반환 */
export function requestOcr(fileId: number, languages?: string): Promise<OcrJob> {
  const qs = languages ? `?languages=${encodeURIComponent(languages)}` : ''
  return apiFetch<OcrJob>(`/api/v1/ocr/files/${fileId}${qs}`, { method: 'POST' })
}

export function getOcrJob(jobId: number): Promise<OcrJob> {
  return apiFetch<OcrJob>(`/api/v1/ocr/jobs/${jobId}`)
}

export function getOcrJobPages(jobId: number): Promise<{ job_id: number; total_pages: number | null; pages: OcrPage[] }> {
  return apiFetch(`/api/v1/ocr/jobs/${jobId}/pages`)
}

export function listOcrJobs(params?: { page?: number; size?: number; status?: OcrStatus }): Promise<OcrJobPage> {
  const qs = new URLSearchParams()
  if (params?.page) qs.set('page', String(params.page))
  if (params?.size) qs.set('size', String(params.size))
  if (params?.status) qs.set('status', params.status)
  const suffix = qs.toString() ? `?${qs}` : ''
  return apiFetch<OcrJobPage>(`/api/v1/ocr/jobs${suffix}`)
}

export function retryOcrJob(jobId: number): Promise<OcrJob> {
  return apiFetch<OcrJob>(`/api/v1/ocr/jobs/${jobId}/retry`, { method: 'POST' })
}
