import { apiFetch } from './client'

/** 공통 파일 메타데이터 — 서버 응답에 내부 저장 경로·키는 포함되지 않는다. */
export interface UploadedFileMeta {
  id: number
  original_name: string
  mime_type: string
  extension: string
  size: number
  sha256: string
  status: string
  created_at: string
  duplicate: boolean
}

export interface FilePage {
  items: UploadedFileMeta[]
  total: number
  page: number
  size: number
}

/** 파일 업로드 — multipart/form-data. 반환 duplicate=true면 기존 파일 재사용. */
export async function uploadFile(file: File): Promise<UploadedFileMeta> {
  const form = new FormData()
  form.append('file', file)
  return apiFetch<UploadedFileMeta>('/api/v1/files', { method: 'POST', body: form })
}

export function listFiles(params?: {
  page?: number
  size?: number
  q?: string
  ext?: string
  from?: string
  to?: string
}): Promise<FilePage> {
  const qs = new URLSearchParams()
  if (params?.page) qs.set('page', String(params.page))
  if (params?.size) qs.set('size', String(params.size))
  if (params?.q) qs.set('q', params.q)
  if (params?.ext) qs.set('ext', params.ext)
  if (params?.from) qs.set('from', params.from)
  if (params?.to) qs.set('to', params.to)
  const suffix = qs.toString() ? `?${qs}` : ''
  return apiFetch<FilePage>(`/api/v1/files${suffix}`)
}

export function getFile(id: number): Promise<UploadedFileMeta> {
  return apiFetch<UploadedFileMeta>(`/api/v1/files/${id}`)
}

/** 다운로드 URL — 인증 헤더가 필요하므로 직접 <a> 링크가 아닌 fetch+blob 처리가 필요하다(4단계-6 UI). */
export function fileDownloadPath(id: number): string {
  return `/api/v1/files/${id}/download`
}

/** 이미지 인라인 미리보기 — PDF는 서버 정책상 미지원 */
export function filePreviewPath(id: number): string {
  return `/api/v1/files/${id}/preview`
}

export function deleteFile(id: number): Promise<void> {
  return apiFetch<void>(`/api/v1/files/${id}`, { method: 'DELETE' })
}
