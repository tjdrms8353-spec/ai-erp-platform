/** AI 문서 자동화 — 4단계-6A. 문서 업로드·파일 관리·처리 현황을 실제 API로 연결.
 * OCR·분석·검토·승인 화면은 6B~6D에서 확장(현재 미구현 영역은 임의 성공 표시 없이 안내). */
import { useCallback, useEffect, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { toUserMessage } from '@/api/errors'
import {
  deleteFile, fileDownloadPath, listFiles, uploadFile, type UploadedFileMeta,
} from '@/api/files'
import { listOcrJobs } from '@/api/ocr'
import { listAnalysisJobs, getAnalysisProviderStatus } from '@/api/analysis'
import { reviewsApi } from '@/api/reviews'
import { env } from '@/lib/env'
import {
  Button, Card, ConfirmDialog, DataTable, EmptyState, ErrorState, Input, Modal,
  PageHeader, Pagination, Select, Spinner, StatusBadge, toast,
} from '@/components/ui'
import { formatDate } from '@/lib/format'
import { roleAtLeast } from '@/lib/menus'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'
import { useAuthStore } from '@/stores/useAuthStore'
import AnalysisTab from '@/pages/ai/AnalysisTab'
import ReviewCenter from '@/pages/ai/ReviewCenter'

const PAGE_SIZE = 20
const MAX_SIZE = 20 * 1024 * 1024 // 서버 제한과 동일 — 20MB
const ALLOWED_EXT = ['pdf', 'jpg', 'jpeg', 'png']

function formatSize(n: number): string {
  if (n >= 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)}MB`
  if (n >= 1024) return `${(n / 1024).toFixed(1)}KB`
  return `${n}B`
}

/** 인증 필요 파일 다운로드 — JWT 헤더가 필요하므로 fetch+blob 처리(공개 URL 미사용) */
async function downloadWithAuth(path: string, filename: string) {
  const { accessToken } = useAuthStore.getState()
  const res = await fetch(`${env.apiBaseUrl}${path}`, {
    headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
  })
  if (!res.ok) throw new Error(`다운로드 실패(${res.status})`)
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url) // 임시 자원 즉시 정리
}

type Tab = 'overview' | 'upload' | 'analysis' | 'reviews' | 'files'

export default function AiDocumentsPage() {
  const { current } = useCurrentWorkspace()
  const wsId = current?.id
  const canWrite = current ? roleAtLeast(current.role, 'member') : false
  const [tab, setTab] = useState<Tab>('overview')
  const [focusReviewId, setFocusReviewId] = useState<number>()

  const openReview = (id: number) => {
    setFocusReviewId(id)
    setTab('reviews')
  }

  return (
    <div>
      <PageHeader title="AI 문서 자동화" description="문서 업로드부터 AI 분석·검토·실제 업무 등록까지의 전체 흐름을 관리합니다" />
      <div className="mb-4 flex gap-1 border-b border-gray-200" role="tablist">
        {([['overview', '처리 현황'], ['upload', '문서 업로드'], ['analysis', 'AI 분석'], ['reviews', '검토·승인'], ['files', '파일 관리']] as [Tab, string][]).map(([key, label]) => (
          <button
            key={key}
            role="tab"
            aria-selected={tab === key}
            onClick={() => setTab(key)}
            className={`px-4 py-2 text-sm font-medium border-b-2 -mb-px ${
              tab === key ? 'border-blue-600 text-blue-700' : 'border-transparent text-gray-500 hover:text-gray-700'
            }`}
          >
            {label}
          </button>
        ))}
      </div>
      {tab === 'overview' && <OverviewTab wsId={wsId} onGoUpload={() => setTab('upload')} />}
      {tab === 'upload' && <UploadTab wsId={wsId} canWrite={canWrite} />}
      {tab === 'analysis' && <AnalysisTab wsId={wsId} canWrite={canWrite} onOpenReview={openReview} />}
      {tab === 'reviews' && <ReviewCenter wsId={wsId} canWrite={canWrite} focusReviewId={focusReviewId} />}
      {tab === 'files' && <FilesTab wsId={wsId} canWrite={canWrite} />}
    </div>
  )
}

/* ---------- 처리 현황 — 실제 API total 집계(현재 페이지 건수 아님) ---------- */
function OverviewTab({ wsId, onGoUpload }: { wsId?: number; onGoUpload: () => void }) {
  const filesQ = useQuery({ queryKey: ['ai-files-total', wsId], queryFn: () => listFiles({ page: 1, size: 1 }), enabled: !!wsId })
  const ocrQ = useQuery({ queryKey: ['ai-ocr-jobs', wsId], queryFn: () => listOcrJobs({ page: 1, size: 1 }), enabled: !!wsId })
  const ocrProcQ = useQuery({ queryKey: ['ai-ocr-proc', wsId], queryFn: () => listOcrJobs({ page: 1, size: 1, status: 'processing' }), enabled: !!wsId })
  const analysisQ = useQuery({ queryKey: ['ai-analysis-jobs', wsId], queryFn: () => listAnalysisJobs({ page: 1, size: 1 }), enabled: !!wsId })
  const reviewPendingQ = useQuery({ queryKey: ['ai-reviews-pending', wsId], queryFn: () => reviewsApi.list({ status: 'pending', size: 1 }), enabled: !!wsId })
  const reviewApprovedQ = useQuery({ queryKey: ['ai-reviews-approved', wsId], queryFn: () => reviewsApi.list({ status: 'approved', size: 1 }), enabled: !!wsId })
  const registeredQ = useQuery({ queryKey: ['ai-reviews-registered', wsId], queryFn: () => reviewsApi.list({ status: 'registered', size: 1 }), enabled: !!wsId })
  const providerQ = useQuery({ queryKey: ['ai-provider', wsId], queryFn: getAnalysisProviderStatus, enabled: !!wsId })

  const stats: { label: string; value?: number; loading: boolean }[] = [
    { label: '전체 문서', value: filesQ.data?.total, loading: filesQ.isLoading },
    { label: 'OCR 처리 중', value: ocrProcQ.data?.total, loading: ocrProcQ.isLoading },
    { label: 'OCR 작업 전체', value: ocrQ.data?.total, loading: ocrQ.isLoading },
    { label: 'AI 분석 작업', value: analysisQ.data?.total, loading: analysisQ.isLoading },
    { label: '검토 필요', value: reviewPendingQ.data?.total, loading: reviewPendingQ.isLoading },
    { label: '승인 완료', value: reviewApprovedQ.data?.total, loading: reviewApprovedQ.isLoading },
    { label: '등록 완료', value: registeredQ.data?.total, loading: registeredQ.isLoading },
  ]

  const provider = providerQ.data

  return (
    <div className="space-y-4">
      {provider && (
        <Card title="AI 분석 방식">
          <div className="flex flex-wrap items-center gap-3 text-sm">
            <StatusBadge status={provider.available ? 'active' : 'inactive'} />
            <span>
              {provider.provider === 'ollama'
                ? `로컬 LLM(Ollama) — 모델 ${provider.model ?? '미확인'}`
                : provider.provider === 'rules'
                  ? '규칙 기반 분석 — AI 모델 추론이 아닙니다'
                  : provider.provider === 'mock'
                    ? 'Mock 분석 — 실제 분석이 아닙니다'
                    : provider.provider}
            </span>
            {!provider.available && (
              <span className="text-amber-700">
                현재 AI 분석을 사용할 수 없습니다. 기존 ERP·개인 관리 기능은 정상 동작합니다.
                {provider.unavailable_reason ? ` (${provider.unavailable_reason})` : ''}
              </span>
            )}
          </div>
        </Card>
      )}
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4 lg:grid-cols-7">
        {stats.map((s) => (
          <div key={s.label} className="rounded-lg border border-gray-200 bg-white p-3">
            <div className="text-xs text-gray-500">{s.label}</div>
            <div className="mt-1 text-xl font-semibold text-gray-900">
              {s.loading ? <Spinner /> : (s.value ?? '-')}
            </div>
          </div>
        ))}
      </div>
      <Card title="시작하기" actions={<Button onClick={onGoUpload}>문서 업로드</Button>}>
        <ol className="list-decimal space-y-1 pl-5 text-sm text-gray-600">
          <li>문서를 업로드합니다(PDF·JPG·PNG, 20MB 이하).</li>
          <li>AI 분석을 시작하면 OCR → AI 분석 → 업무 매핑이 순차 진행됩니다.</li>
          <li>AI 추출 결과를 원본과 비교·수정한 후 서버 검증을 거쳐 승인합니다.</li>
          <li>승인 후 실제 업무 등록을 명시적으로 요청해야 반영됩니다.</li>
        </ol>
        <p className="mt-2 text-xs text-gray-400">AI 분석 탭에서 OCR·분석·매핑을 실행하고, 검토·승인 탭에서 원본 비교 후 명시적으로 승인·등록합니다.</p>
      </Card>
    </div>
  )
}

/* ---------- 문서 업로드 — 드래그 앤 드롭 + 순차 업로드(서버는 요청당 1개) ---------- */
interface UploadItem {
  file: File
  state: 'waiting' | 'uploading' | 'done' | 'failed' | 'duplicate'
  message?: string
}

function UploadTab({ wsId, canWrite }: { wsId?: number; canWrite: boolean }) {
  const [items, setItems] = useState<UploadItem[]>([])
  const [dragOver, setDragOver] = useState(false)
  const uploadingRef = useRef(false)
  const inputRef = useRef<HTMLInputElement>(null)
  const queryClient = useQueryClient()

  const validate = (f: File): string | null => {
    const ext = f.name.split('.').pop()?.toLowerCase() ?? ''
    if (!ALLOWED_EXT.includes(ext)) return `지원하지 않는 형식입니다(PDF·JPG·PNG만 가능): ${f.name}`
    if (f.size > MAX_SIZE) return `파일당 20MB를 초과했습니다: ${f.name}(${formatSize(f.size)})`
    if (f.size === 0) return `빈 파일입니다: ${f.name}`
    return null
  }

  const addFiles = (files: FileList | File[]) => {
    const next: UploadItem[] = []
    for (const f of Array.from(files)) {
      const err = validate(f)
      if (err) {
        toast.error(err)
        continue
      }
      next.push({ file: f, state: 'waiting' })
    }
    if (next.length) setItems((prev) => [...prev, ...next])
  }

  /** 순차 업로드 — 진행 중 중복 실행 방지. 가짜 진행률 없이 상태만 표시. */
  const runUploads = useCallback(async () => {
    if (uploadingRef.current) return
    uploadingRef.current = true
    try {
      while (true) {
        let idx = -1
        setItems((prev) => {
          idx = prev.findIndex((it) => it.state === 'waiting')
          if (idx === -1) return prev
          const copy = [...prev]
          copy[idx] = { ...copy[idx], state: 'uploading' }
          return copy
        })
        await new Promise((r) => setTimeout(r, 0)) // 상태 반영 대기
        const current = await new Promise<UploadItem | null>((resolve) => {
          setItems((prev) => {
            const i = prev.findIndex((it) => it.state === 'uploading')
            resolve(i >= 0 ? prev[i] : null)
            return prev
          })
        })
        if (!current) break
        try {
          const meta = await uploadFile(current.file)
          setItems((prev) => prev.map((it) => it === current || it.file === current.file && it.state === 'uploading'
            ? { ...it, state: meta.duplicate ? 'duplicate' : 'done', message: meta.duplicate ? '동일 파일이 존재하여 기존 파일을 재사용합니다' : '업로드 완료' }
            : it))
          queryClient.invalidateQueries({ queryKey: ['ai-files'] })
          queryClient.invalidateQueries({ queryKey: ['ai-files-total'] })
        } catch (e) {
          setItems((prev) => prev.map((it) => it.file === current.file && it.state === 'uploading'
            ? { ...it, state: 'failed', message: toUserMessage(e) }
            : it))
        }
        if (idx === -1) break
      }
    } finally {
      uploadingRef.current = false
    }
  }, [queryClient])

  useEffect(() => {
    if (items.some((it) => it.state === 'waiting')) void runUploads()
  }, [items, runUploads])

  if (!wsId) return null

  return (
    <div className="space-y-4">
      {!canWrite && (
        <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
          조회 전용 역할은 문서를 업로드할 수 없습니다.
        </p>
      )}
      <div
        onDragOver={(e) => { e.preventDefault(); setDragOver(true) }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => { e.preventDefault(); setDragOver(false); if (canWrite) addFiles(e.dataTransfer.files) }}
        className={`flex flex-col items-center justify-center rounded-xl border-2 border-dashed p-10 text-center transition-colors ${
          dragOver ? 'border-blue-500 bg-blue-50' : 'border-gray-300 bg-gray-50'
        }`}
      >
        <p className="text-sm text-gray-600">파일을 여기에 드래그하거나</p>
        <Button className="mt-3" disabled={!canWrite} onClick={() => inputRef.current?.click()}>
          파일 선택
        </Button>
        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".pdf,.jpg,.jpeg,.png"
          className="hidden"
          onChange={(e) => { if (e.target.files) addFiles(e.target.files); e.target.value = '' }}
        />
        <p className="mt-3 text-xs text-gray-400">PDF·JPG·JPEG·PNG, 파일당 20MB 이하. 여러 파일은 순차적으로 업로드됩니다.</p>
      </div>
      {items.length > 0 && (
        <Card title="업로드 목록" actions={
          <Button variant="secondary" onClick={() => setItems((prev) => prev.filter((it) => it.state === 'waiting' || it.state === 'uploading'))}>
            완료 항목 정리
          </Button>
        }>
          <ul className="divide-y divide-gray-100">
            {items.map((it, i) => (
              <li key={`${it.file.name}-${i}`} className="flex items-center gap-3 py-2 text-sm">
                <span className="flex-1 truncate" title={it.file.name}>{it.file.name}</span>
                <span className="text-xs text-gray-400">{formatSize(it.file.size)}</span>
                {it.state === 'uploading' && <span className="flex items-center gap-1 text-blue-600"><Spinner /> 처리 중</span>}
                {it.state === 'waiting' && <span className="text-gray-500">대기 중</span>}
                {it.state === 'done' && <span className="text-green-600">완료</span>}
                {it.state === 'duplicate' && <span className="text-amber-600" title={it.message}>기존 파일 재사용</span>}
                {it.state === 'failed' && <span className="text-red-600" title={it.message}>실패 — {it.message}</span>}
                {it.state === 'failed' && (
                  <Button variant="secondary" onClick={() => setItems((prev) => prev.map((x) => x === it ? { ...x, state: 'waiting' } : x))}>
                    재시도
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </Card>
      )}
    </div>
  )
}

/* ---------- 파일 관리 — 검색·필터·다운로드·미리보기·삭제 ---------- */
function FilesTab({ wsId, canWrite }: { wsId?: number; canWrite: boolean }) {
  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const [search, setSearch] = useState('')
  const [ext, setExt] = useState('')
  const [deleting, setDeleting] = useState<UploadedFileMeta | null>(null)
  const [preview, setPreview] = useState<UploadedFileMeta | null>(null)
  const queryClient = useQueryClient()

  const params = { page, size: PAGE_SIZE, q: search || undefined, ext: ext || undefined }
  const listQ = useQuery({
    queryKey: ['ai-files', wsId, params],
    queryFn: () => listFiles(params),
    enabled: !!wsId,
  })

  const deleteMutation = useMutation({
    mutationFn: (id: number) => deleteFile(id),
    onSuccess: () => {
      toast.success('파일을 삭제했습니다')
      setDeleting(null)
      queryClient.invalidateQueries({ queryKey: ['ai-files'] })
      queryClient.invalidateQueries({ queryKey: ['ai-files-total'] })
    },
    onError: (e) => {
      // 참조 중 파일 삭제 보호 — 서버 거부 사유를 그대로 안내
      toast.error(toUserMessage(e))
      setDeleting(null)
    },
  })

  const onDownload = async (f: UploadedFileMeta) => {
    try {
      await downloadWithAuth(fileDownloadPath(f.id), f.original_name)
    } catch (e) {
      toast.error(toUserMessage(e))
    }
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2">
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); setPage(1); setSearch(q) }}>
          <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="파일명 검색" aria-label="파일명 검색" />
          <Button type="submit" variant="secondary">검색</Button>
        </form>
        <Select value={ext} onChange={(e) => { setPage(1); setExt(e.target.value) }} aria-label="형식 필터">
          <option value="">전체 형식</option>
          <option value="pdf">PDF</option>
          <option value="jpg">JPG</option>
          <option value="jpeg">JPEG</option>
          <option value="png">PNG</option>
        </Select>
      </div>
      {listQ.isLoading && <Spinner />}
      {listQ.error && <ErrorState error={listQ.error} onRetry={() => listQ.refetch()} />}
      {listQ.data && listQ.data.items.length === 0 && <EmptyState message="업로드된 파일이 없습니다" />}
      {listQ.data && listQ.data.items.length > 0 && (
        <>
          <DataTable
            rows={listQ.data.items}
            columns={[
              { key: 'name', label: '파일명', render: (f) => <span className="block max-w-xs truncate" title={f.original_name}>{f.original_name}</span> },
              { key: 'ext', label: '형식', render: (f) => f.extension.toUpperCase() },
              { key: 'size', label: '크기', render: (f) => formatSize(f.size) },
              { key: 'date', label: '업로드 일시', render: (f) => formatDate(f.created_at) },
              {
                key: 'actions', label: '', render: (f) => (
                  <span className="flex gap-2">
                    {(f.extension === 'png' || f.extension === 'jpg' || f.extension === 'jpeg') && (
                      <Button variant="secondary" onClick={() => setPreview(f)}>미리보기</Button>
                    )}
                    <Button variant="secondary" onClick={() => onDownload(f)}>다운로드</Button>
                    {canWrite && <Button variant="secondary" onClick={() => setDeleting(f)}>삭제</Button>}
                  </span>
                ),
              },
            ]}
          />
          <Pagination page={page} size={PAGE_SIZE} total={listQ.data.total} onPage={setPage} />
          <p className="text-xs text-gray-400">
            PDF 미리보기는 지원하지 않습니다 — 인증된 다운로드로 확인해주세요. 검색·필터는 서버 전체 데이터에 적용됩니다.
          </p>
        </>
      )}
      <ConfirmDialog
        open={!!deleting}
        title="파일 삭제"
        message={deleting ? `'${deleting.original_name}' 파일을 삭제하시겠습니까? OCR·분석·등록에서 참조 중인 파일은 삭제할 수 없습니다.` : ''}
        danger
        confirmLabel="삭제"
        onConfirm={() => deleting && deleteMutation.mutate(deleting.id)}
        onCancel={() => setDeleting(null)}
      />
      {preview && <ImagePreviewModal file={preview} onClose={() => setPreview(null)} />}
    </div>
  )
}

/** 이미지 미리보기 — 인증된 fetch로 blob을 받아 표시. 닫을 때 blob URL 해제. */
function ImagePreviewModal({ file, onClose }: { file: UploadedFileMeta; onClose: () => void }) {
  const [url, setUrl] = useState<string | null>(null)
  const [err, setErr] = useState('')

  useEffect(() => {
    let revoked: string | null = null
    let cancelled = false
    ;(async () => {
      try {
        const { accessToken } = useAuthStore.getState()
        const res = await fetch(`${env.apiBaseUrl}${fileDownloadPath(file.id)}`, {
          headers: accessToken ? { Authorization: `Bearer ${accessToken}` } : {},
        })
        if (!res.ok) throw new Error(`미리보기를 불러오지 못했습니다(${res.status})`)
        const blob = await res.blob()
        if (cancelled) return
        const u = URL.createObjectURL(blob)
        revoked = u
        setUrl(u)
      } catch (e) {
        if (!cancelled) setErr(toUserMessage(e))
      }
    })()
    return () => {
      cancelled = true
      if (revoked) URL.revokeObjectURL(revoked) // 임시 자원 정리
    }
  }, [file.id])

  return (
    <Modal open title={file.original_name} onClose={onClose}>
      {err && <ErrorState message={err} />}
      {!err && !url && <Spinner />}
      {url && <img src={url} alt={file.original_name} className="max-h-[70vh] w-auto max-w-full rounded" />}
    </Modal>
  )
}
