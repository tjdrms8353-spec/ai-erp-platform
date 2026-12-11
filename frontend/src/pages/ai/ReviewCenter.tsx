/** 4단계-6C/6D — AI 추출 결과 검토·수정·승인·실제 업무 등록 화면.
 *
 * 원본 분석값은 덮어쓰지 않고 review_jobs.edited_data만 수정한다.
 * 승인(approved)과 실제 등록(registered)을 명확히 분리하며, 등록은 사용자가 영향 미리보기를
 * 확인한 뒤 별도 버튼으로만 실행한다. 등록 요청은 검토당 고정 멱등키를 사용해 재시도 안전성을 확보한다.
 */
import { useEffect, useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'

import { getAnalysisResult } from '@/api/analysis'
import {
  getPurchase, listCustomers, listExpenseCategories, listProducts, listPurchasesFull,
  type Customer, type Product,
} from '@/api/b2b'
import { fileDownloadPath, filePreviewPath, getFile } from '@/api/files'
import { getMappingJob, type MappingDetail } from '@/api/mapping'
import { getOcrJob } from '@/api/ocr'
import { listAccounts, listCategories } from '@/api/personal'
import { invalidateKeysForTarget, reviewsApi, type ReviewDetail, type ReviewStatus } from '@/api/reviews'
import { toUserMessage } from '@/api/errors'
import { env } from '@/lib/env'
import {
  Button, Card, ConfirmDialog, DataTable, EmptyState, ErrorState, Input, Modal,
  Pagination, Select, Spinner, StatusBadge, toast,
} from '@/components/ui'
import { useAuthStore } from '@/stores/useAuthStore'
import { useWorkspaceStore } from '@/stores/useWorkspaceStore'

const STATUS_LABELS: Record<string, string> = {
  pending: '검토 대기',
  validated: '검증 통과',
  needs_edit: '수정 필요',
  approved: '승인 완료(등록 전)',
  rejected: '반려',
  registering: '등록 처리 중',
  registered: '등록 완료',
  register_failed: '등록 실패',
  cancelled: '취소',
}

const TARGET_LABELS: Record<string, string> = {
  b2b_expense: '기업 경비',
  b2b_purchase_draft: '매입 발주 초안',
  b2b_sale_quote_draft: '매출 견적 초안',
  b2b_purchase_receipt_candidate: '기존 발주 입고',
  b2c_transaction: '개인 수입·지출',
  b2c_document: '개인 문서함',
}

const REGISTER_LINKS: Record<string, string> = {
  expense: '/app/expenses',
  purchase: '/app/purchases',
  sale: '/app/sales',
  personal_transaction: '/app/transactions',
  personal_document: '/app/documents',
}

type Draft = Record<string, unknown>
type ItemRow = Record<string, unknown>

function text(v: unknown): string {
  if (v == null) return ''
  if (typeof v === 'object') return JSON.stringify(v)
  return String(v)
}

function asRows(v: unknown): ItemRow[] {
  return Array.isArray(v) ? (v as ItemRow[]).map((x) => ({ ...(x ?? {}) })) : []
}

function sameValue(a: unknown, b: unknown): boolean {
  return JSON.stringify(a ?? null) === JSON.stringify(b ?? null)
}

function numberOrNull(v: string): number | null {
  return v ? Number(v) : null
}

function statusText(status?: string | null): string {
  return STATUS_LABELS[status ?? ''] ?? status ?? '-'
}

async function downloadAuthenticated(path: string, filename: string) {
  const { accessToken } = useAuthStore.getState()
  const ws = useWorkspaceStore.getState().currentWorkspaceId
  const headers: Record<string, string> = {}
  if (accessToken) headers.Authorization = `Bearer ${accessToken}`
  if (ws) headers['X-Workspace-Id'] = String(ws)
  const res = await fetch(`${env.apiBaseUrl}${path}`, { headers })
  if (!res.ok) throw new Error(`다운로드 실패(${res.status})`)
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
  URL.revokeObjectURL(url)
}

export default function ReviewCenter({ wsId, canWrite, focusReviewId }: {
  wsId?: number
  canWrite: boolean
  focusReviewId?: number
}) {
  const [page, setPage] = useState(1)
  const [status, setStatus] = useState<ReviewStatus | ''>('')
  const [selectedId, setSelectedId] = useState<number>()

  useEffect(() => {
    if (focusReviewId) setSelectedId(focusReviewId)
  }, [focusReviewId])

  const listQ = useQuery({
    queryKey: ['ai-reviews', wsId, page, status],
    queryFn: () => reviewsApi.list({ page, size: 10, status: status || undefined }),
    enabled: !!wsId,
  })

  return (
    <div className="space-y-4">
      <div className="grid gap-4 xl:grid-cols-[380px_minmax(0,1fr)]">
        <Card title="검토 작업 목록">
          <div className="mb-3 flex gap-2">
            <Select value={status} onChange={(e) => { setPage(1); setStatus(e.target.value as ReviewStatus | '') }} aria-label="검토 상태 필터">
              <option value="">전체 상태</option>
              {Object.entries(STATUS_LABELS).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
            </Select>
          </div>
          {listQ.isLoading && <Spinner />}
          {listQ.error && <ErrorState error={listQ.error} onRetry={() => listQ.refetch()} />}
          {listQ.data && listQ.data.items.length === 0 && <EmptyState message="검토할 문서가 없습니다" />}
          {listQ.data && listQ.data.items.length > 0 && (
            <>
              <ul className="divide-y divide-slate-100">
                {listQ.data.items.map((job) => (
                  <li key={job.id}>
                    <button
                      type="button"
                      onClick={() => setSelectedId(job.id)}
                      className={`w-full rounded-lg px-3 py-2 text-left text-sm hover:bg-slate-50 ${selectedId === job.id ? 'bg-blue-50' : ''}`}
                    >
                      <span className="flex items-center justify-between gap-2">
                        <span className="font-medium text-slate-800">검토 #{job.id}</span>
                        <StatusBadge status={job.status} />
                      </span>
                      <span className="mt-1 block text-xs text-slate-500">
                        {TARGET_LABELS[job.target_code ?? ''] ?? job.target_code ?? '등록 대상 없음'} · {statusText(job.status)}
                      </span>
                    </button>
                  </li>
                ))}
              </ul>
              <Pagination page={page} size={10} total={listQ.data.total} onPage={setPage} />
            </>
          )}
        </Card>
        {selectedId ? (
          <ReviewDetailEditor key={selectedId} wsId={wsId!} reviewId={selectedId} canWrite={canWrite} />
        ) : (
          <Card><EmptyState message="왼쪽 목록에서 검토 작업을 선택해주세요" /></Card>
        )}
      </div>
    </div>
  )
}

function ReviewDetailEditor({ wsId, reviewId, canWrite }: {
  wsId: number
  reviewId: number
  canWrite: boolean
}) {
  const queryClient = useQueryClient()
  const [draft, setDraft] = useState<Draft>({})
  const [reason, setReason] = useState('')
  const [approveOpen, setApproveOpen] = useState(false)
  const [registerOpen, setRegisterOpen] = useState(false)
  const [rejectOpen, setRejectOpen] = useState(false)
  const [rejectReason, setRejectReason] = useState('')

  const detailQ = useQuery({
    queryKey: ['ai-review-detail', wsId, reviewId],
    queryFn: () => reviewsApi.get(reviewId),
    refetchInterval: (query) => {
      const data = query.state.data as ReviewDetail | undefined
      return data?.status === 'registering' ? 1500 : false
    },
  })
  const detail = detailQ.data

  useEffect(() => {
    if (!detail) return
    // 서버 버전이 바뀔 때만 입력값을 재동기화 — 사용자가 입력 중인 값을 polling이 덮어쓰지 않는다.
    setDraft(JSON.parse(JSON.stringify(detail.edited_data ?? {})) as Draft)
    setReason('')
  }, [detail?.id, detail?.version])

  const mappingQ = useQuery({
    queryKey: ['ai-review-mapping', wsId, detail?.mapping_job_id],
    queryFn: () => getMappingJob(detail!.mapping_job_id),
    enabled: !!detail?.mapping_job_id,
  })

  const edits = useMemo(() => {
    if (!detail) return {}
    const original = detail.edited_data ?? {}
    const out: Draft = {}
    for (const [key, value] of Object.entries(draft)) {
      if (!sameValue(value, original[key])) out[key] = value
    }
    return out
  }, [draft, detail])

  const invalidateReviewData = () => {
    void queryClient.invalidateQueries({ queryKey: ['ai-review-detail', wsId, reviewId] })
    void queryClient.invalidateQueries({ queryKey: ['ai-reviews', wsId] })
    void queryClient.invalidateQueries({ queryKey: ['ai-review-list-restore', wsId] })
    void queryClient.invalidateQueries({ queryKey: ['ai-reviews-pending', wsId] })
    void queryClient.invalidateQueries({ queryKey: ['ai-reviews-approved', wsId] })
    void queryClient.invalidateQueries({ queryKey: ['ai-reviews-registered', wsId] })
  }

  const editMutation = useMutation({
    mutationFn: () => reviewsApi.edit(reviewId, edits, detail!.version, reason || undefined),
    onSuccess: () => {
      toast.success('수정 내용을 저장했습니다 — 최신 서버 검증을 실행해주세요')
      invalidateReviewData()
    },
    onError: (e) => {
      toast.error(`${toUserMessage(e)} — 최신 서버 상태를 다시 조회했습니다`)
      invalidateReviewData()
    },
  })

  const revalidateMutation = useMutation({
    mutationFn: () => reviewsApi.revalidate(reviewId),
    onSuccess: (job) => {
      toast.success(job.validation?.errors?.length ? '서버 검증 결과 오류가 남아 있습니다' : '최신 서버 검증을 통과했습니다')
      invalidateReviewData()
    },
    onError: (e) => { toast.error(toUserMessage(e)); invalidateReviewData() },
  })

  const approveMutation = useMutation({
    mutationFn: () => reviewsApi.approve(reviewId, detail!.version),
    onSuccess: () => {
      setApproveOpen(false)
      toast.success('승인되었습니다 — 아직 실제 업무 등록은 되지 않았습니다')
      invalidateReviewData()
    },
    onError: (e) => { setApproveOpen(false); toast.error(toUserMessage(e)); invalidateReviewData() },
  })

  const rejectMutation = useMutation({
    mutationFn: () => reviewsApi.reject(reviewId, rejectReason),
    onSuccess: () => {
      setRejectOpen(false)
      setRejectReason('')
      toast.success('검토를 반려했습니다')
      invalidateReviewData()
    },
    onError: (e) => { toast.error(toUserMessage(e)); invalidateReviewData() },
  })

  const reopenMutation = useMutation({
    mutationFn: () => reviewsApi.reopen(reviewId),
    onSuccess: () => { toast.success('검토를 다시 시작했습니다'); invalidateReviewData() },
    onError: (e) => { toast.error(toUserMessage(e)); invalidateReviewData() },
  })

  const registerMutation = useMutation({
    mutationFn: () => reviewsApi.register(reviewId, detail!.version, `review-${reviewId}-register`),
    onSuccess: (job) => {
      setRegisterOpen(false)
      if (job.status === 'registered') toast.success('실제 업무 등록이 완료되었습니다')
      else toast.error('등록이 완료되지 않았습니다 — 상태를 확인해주세요')
      for (const key of invalidateKeysForTarget(job.target_code, wsId)) {
        void queryClient.invalidateQueries({ queryKey: key })
      }
      invalidateReviewData()
    },
    onError: (e) => {
      setRegisterOpen(false)
      toast.error(`${toUserMessage(e)} — 네트워크 오류였다면 실제 등록 상태를 다시 조회했습니다`)
      invalidateReviewData()
      void queryClient.invalidateQueries({ queryKey: ['ai-review-registration', wsId, reviewId] })
    },
  })

  const registrationQ = useQuery({
    queryKey: ['ai-review-registration', wsId, reviewId],
    queryFn: () => reviewsApi.registration(reviewId),
    enabled: !!detail && ['registered', 'register_failed'].includes(detail.status),
  })

  if (detailQ.isLoading) return <Card><Spinner /></Card>
  if (detailQ.error) return <Card><ErrorState error={detailQ.error} onRetry={() => detailQ.refetch()} /></Card>
  if (!detail) return <Card><EmptyState message="검토 작업을 찾을 수 없습니다" /></Card>

  const locked = ['registering', 'registered'].includes(detail.status)
  const canEdit = canWrite && !locked
  const dirty = Object.keys(edits).length > 0
  const validation = detail.validation ?? { errors: [], warnings: [] }
  const canApprove = canWrite && ['pending', 'validated', 'needs_edit', 'register_failed'].includes(detail.status) && !dirty
  const canRegister = canWrite && ['approved', 'register_failed'].includes(detail.status) && !dirty
  const targetLabel = TARGET_LABELS[detail.target_code ?? ''] ?? detail.target_code ?? '등록 대상 없음'
  const registerLink = detail.registered_record_type ? REGISTER_LINKS[detail.registered_record_type] : undefined

  return (
    <div className="space-y-4">
      <Card
        title={`검토 #${detail.id} — ${targetLabel}`}
        actions={<div className="flex items-center gap-2"><StatusBadge status={detail.status} /><span className="text-xs text-slate-500">버전 {detail.version}</span></div>}
      >
        <div className="space-y-3 text-sm">
          <div className="flex flex-wrap gap-2 text-xs text-slate-500">
            <span>문서 유형: {detail.doc_type_code}</span>
            <span>방향: {detail.direction ?? 'unknown'}</span>
            <span>원본 파일: {detail.source.file_name ?? `#${detail.uploaded_file_id}`}</span>
          </div>
          {!canWrite && <p className="rounded-lg bg-amber-50 p-2 text-amber-800">조회 전용 역할은 수정·승인·등록을 할 수 없습니다.</p>}
          {detail.status === 'approved' && (
            <p className="rounded-lg border border-blue-200 bg-blue-50 p-3 text-blue-800">
              승인은 완료됐지만 실제 업무 등록은 아직 실행되지 않았습니다. 아래 영향 미리보기를 확인한 뒤 등록 버튼을 눌러야 반영됩니다.
            </p>
          )}
          {detail.status === 'register_failed' && (
            <p className="rounded-lg border border-red-200 bg-red-50 p-3 text-red-700">
              등록 실패: {detail.register_error_detail ?? detail.register_error_code ?? '원인 확인 필요'} — 업무 데이터는 롤백됐습니다. 원인 해결 후 같은 검토에서 안전하게 재시도할 수 있습니다.
            </p>
          )}
          {detail.status === 'registered' && (
            <div className="rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-emerald-800">
              실제 업무 등록이 완료되었습니다.
              {registerLink && <Link className="ml-2 font-medium underline" to={registerLink}>등록된 업무 화면으로 이동</Link>}
            </div>
          )}
          {detail.approved_version == null && detail.status === 'needs_edit' && detail.edit_history.length > 0 && (
            <p className="rounded-lg border border-amber-200 bg-amber-50 p-2 text-amber-800">
              승인 이후 수정되었거나 아직 승인되지 않았습니다. 최신 서버 검증 후 다시 승인해야 합니다.
            </p>
          )}
        </div>
      </Card>

      <SourceComparison detail={detail} mapping={mappingQ.data} />

      <Card title="AI 추출값 검토 및 수정" actions={
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" disabled={!canEdit || !dirty || editMutation.isPending} onClick={() => editMutation.mutate()}>
            {editMutation.isPending ? '저장 중…' : '수정 저장'}
          </Button>
          <Button variant="secondary" disabled={!canWrite || locked || dirty || revalidateMutation.isPending} onClick={() => revalidateMutation.mutate()}>
            {revalidateMutation.isPending ? '검증 중…' : '최신 서버 검증'}
          </Button>
        </div>
      }>
        <div className="mb-4 grid gap-2">
          <Input value={reason} onChange={(e) => setReason(e.target.value)} placeholder="수정 사유(예: 원문 영수증 금액 6,500원 확인)" aria-label="수정 사유" disabled={!canEdit} />
          <p className="text-xs text-slate-400">
            예시: AI가 6,501원으로 잘못 추출한 금액을 원본 확인 후 6,500원으로 수정하면 수정 이력에 사유와 함께 기록됩니다.
            프론트엔드 계산은 참고용이며 승인 가능 여부와 업무 금액은 서버 검증·계산을 따릅니다.
          </p>
        </div>
        <ValidationPanel validation={validation} warnings={detail.warnings} />
        <ReviewFields
          detail={detail}
          mapping={mappingQ.data}
          draft={draft}
          setDraft={setDraft}
          canEdit={canEdit}
          wsId={wsId}
        />
      </Card>

      <Card title="승인 및 실제 업무 등록">
        <div className="space-y-4 text-sm">
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-3">
            <h4 className="mb-2 font-medium text-slate-700">실제 업무 영향 미리보기(읽기 전용)</h4>
            <ul className="list-disc pl-5 text-slate-700">
              {(detail.impact_preview?.impacts ?? []).map((x) => <li key={x}>{x}</li>)}
            </ul>
            <p className="mt-2 text-xs text-slate-500">{detail.impact_preview?.note}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            {['rejected', 'cancelled'].includes(detail.status) ? (
              <Button variant="secondary" disabled={!canWrite || reopenMutation.isPending} onClick={() => reopenMutation.mutate()}>검토 재개</Button>
            ) : (
              <>
                <Button disabled={!canApprove || approveMutation.isPending} onClick={() => setApproveOpen(true)}>
                  승인(등록 아님)
                </Button>
                <Button variant="secondary" disabled={!canWrite || locked || rejectMutation.isPending} onClick={() => setRejectOpen(true)}>
                  반려
                </Button>
                <Button variant="danger" disabled={!canRegister || registerMutation.isPending} onClick={() => setRegisterOpen(true)}>
                  {registerMutation.isPending ? '등록 요청 중…' : detail.status === 'register_failed' ? '실제 업무 등록 재시도' : '실제 업무 등록'}
                </Button>
              </>
            )}
          </div>
          {dirty && <p className="text-xs text-amber-700">저장되지 않은 수정이 있습니다. 저장 후 승인·등록할 수 있습니다.</p>}
          {registrationQ.data && (
            <div className="rounded-lg bg-slate-50 p-3 text-xs text-slate-600">
              <div>등록 레코드: {registrationQ.data.registered_record_type ?? '-'} #{registrationQ.data.registered_record_id ?? '-'}</div>
              <div>등록 시각: {registrationQ.data.registered_at ?? '-'}</div>
              <div>원본 증빙: 파일 #{registrationQ.data.evidence.file_id}, 분석 #{registrationQ.data.evidence.ai_analysis_id}, 매핑 #{registrationQ.data.evidence.mapping_job_id}</div>
            </div>
          )}
        </div>
      </Card>

      <Card title="원본 매핑값과 현재 수정값 비교">
        <OriginalComparison detail={detail} draft={draft} />
      </Card>

      <Card title="수정 이력">
        {detail.edit_history.length === 0 ? <EmptyState message="수정 이력이 없습니다" /> : (
          <DataTable
            rows={[...detail.edit_history].reverse()}
            columns={[
              { key: 'field', label: '필드' },
              { key: 'before', label: '이전 값', render: (h) => <span className="break-all">{text(h.before) || '-'}</span> },
              { key: 'after', label: '수정 값', render: (h) => <span className="break-all">{text(h.after) || '-'}</span> },
              { key: 'reason', label: '사유', render: (h) => h.reason ?? '-' },
              { key: 'at', label: '시각', render: (h) => String(h.at ?? '-') },
            ]}
          />
        )}
      </Card>

      <ConfirmDialog
        open={approveOpen}
        title="검토 승인"
        message="현재 수정 데이터를 승인하시겠습니까? 승인만으로는 실제 업무에 반영되지 않으며, 이후 별도 등록 확인이 필요합니다."
        confirmLabel="승인"
        confirmDisabled={approveMutation.isPending}
        onConfirm={() => approveMutation.mutate()}
        onCancel={() => setApproveOpen(false)}
      />
      <ConfirmDialog
        open={registerOpen}
        title="실제 업무 등록 확인"
        message={`정말 실제 업무 데이터로 등록하시겠습니까?\n${(detail.impact_preview?.impacts ?? []).join('\n')}\n이 작업은 승인과 달리 실제 ERP/개인 데이터에 반영됩니다.\n모달을 닫아도 이미 시작된 서버 등록이 취소되지 않으며, 처리 상태는 검토 화면에서 다시 확인할 수 있습니다.`}
        confirmLabel="실제 등록 실행"
        danger
        confirmDisabled={registerMutation.isPending}
        onConfirm={() => registerMutation.mutate()}
        onCancel={() => setRegisterOpen(false)}
      />
      <Modal open={rejectOpen} title="검토 반려" onClose={() => setRejectOpen(false)}>
        <div className="space-y-3">
          <Input value={rejectReason} onChange={(e) => setRejectReason(e.target.value)} placeholder="반려 사유를 입력해주세요" aria-label="반려 사유" />
          <div className="flex justify-end gap-2">
            <Button variant="secondary" onClick={() => setRejectOpen(false)}>취소</Button>
            <Button variant="danger" disabled={!rejectReason.trim() || rejectMutation.isPending} onClick={() => rejectMutation.mutate()}>반려</Button>
          </div>
        </div>
      </Modal>
    </div>
  )
}

function ValidationPanel({ validation, warnings }: {
  validation: { fatal?: boolean; errors?: string[]; warnings?: string[]; validated_at?: string }
  warnings: string[]
}) {
  const errors = validation.errors ?? []
  const validationWarnings = validation.warnings ?? []
  if (!errors.length && !validationWarnings.length && !warnings.length) {
    return <p className="mb-4 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-sm text-emerald-800">현재 서버 검증 오류가 없습니다.</p>
  }
  return (
    <div className="mb-4 space-y-2 text-sm">
      {errors.length > 0 && (
        <ul className="rounded-lg border border-red-200 bg-red-50 p-3 text-red-700">
          {errors.map((x) => <li key={x}>• {x}</li>)}
        </ul>
      )}
      {[...validationWarnings, ...warnings].length > 0 && (
        <ul className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-amber-800">
          {[...validationWarnings, ...warnings].map((x) => <li key={x}>• {x}</li>)}
        </ul>
      )}
    </div>
  )
}

function ReviewFields({ detail, mapping, draft, setDraft, canEdit, wsId }: {
  detail: ReviewDetail
  mapping?: MappingDetail
  draft: Draft
  setDraft: (fn: (prev: Draft) => Draft) => void
  canEdit: boolean
  wsId: number
}) {
  const target = detail.target_code ?? ''
  const [customerSearch, setCustomerSearch] = useState('')
  const [productSearch, setProductSearch] = useState('')
  const isB2B = target.startsWith('b2b')
  const needsCustomer = ['b2b_expense', 'b2b_purchase_draft', 'b2b_sale_quote_draft'].includes(target)
  const needsItems = ['b2b_purchase_draft', 'b2b_sale_quote_draft', 'b2b_purchase_receipt_candidate'].includes(target)
  const needsAccount = target === 'b2c_transaction'
  const needsPurchase = target === 'b2b_purchase_receipt_candidate'

  const customersQ = useQuery({
    queryKey: ['review-customers', wsId, customerSearch],
    queryFn: () => listCustomers({ page: 1, size: 50, q: customerSearch || undefined }),
    enabled: needsCustomer,
  })
  const productsQ = useQuery({
    queryKey: ['review-products', wsId, productSearch],
    queryFn: () => listProducts({ page: 1, size: 100, q: productSearch || undefined }),
    enabled: needsItems && target !== 'b2b_purchase_receipt_candidate',
  })
  const accountsQ = useQuery({ queryKey: ['review-accounts', wsId], queryFn: listAccounts, enabled: needsAccount })
  const personalCategoriesQ = useQuery({ queryKey: ['review-personal-categories', wsId], queryFn: listCategories, enabled: needsAccount })
  const expenseCategoriesQ = useQuery({ queryKey: ['review-expense-categories', wsId], queryFn: listExpenseCategories, enabled: target === 'b2b_expense' })
  const purchasesQ = useQuery({
    queryKey: ['review-purchases', wsId],
    queryFn: () => listPurchasesFull({ page: 1, size: 100 }),
    enabled: needsPurchase,
  })

  const set = (key: string, value: unknown) => setDraft((prev) => ({ ...prev, [key]: value }))
  const input = (key: string, label: string, type = 'text', hint?: string) => (
    <label className="block text-sm">
      <span className="mb-1 block font-medium text-slate-700">{label}</span>
      <Input type={type} aria-label={label} value={text(draft[key])} disabled={!canEdit} onChange={(e) => set(key, e.target.value)} />
      {hint && <span className="mt-1 block text-xs text-slate-400">{hint}</span>}
    </label>
  )

  return (
    <div className="space-y-5">
      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {target === 'b2c_transaction' && input('txn_date', '거래일', 'date')}
        {target === 'b2b_expense' && input('expense_date', '경비 발생일', 'date')}
        {target === 'b2b_purchase_draft' && input('order_date', '발주일', 'date')}
        {target === 'b2b_sale_quote_draft' && input('issue_date', '견적일', 'date')}
        {target === 'b2b_purchase_receipt_candidate' && input('received_date', '실제 입고일', 'date')}
        {target === 'b2c_document' && input('doc_date', '문서일', 'date')}
        {['b2b_expense', 'b2c_transaction'].includes(target) && input('amount', '금액', 'text', '서버 금액 검증 기준을 통과해야 승인됩니다')}
        {target !== 'b2c_document' && input('payment_method', '결제 수단')}
        {target === 'b2b_expense' && input('payee', '지급처')}
        <label className="block text-sm">
          <span className="mb-1 block font-medium text-slate-700">매입·매출 방향</span>
          <Select value={text(draft.direction ?? detail.direction ?? 'unknown')} disabled={!canEdit} onChange={(e) => set('direction', e.target.value)}>
            <option value="unknown">불명</option>
            <option value="purchase">매입·수신</option>
            <option value="sale">매출·발행</option>
          </Select>
          <span className="mt-1 block text-xs text-slate-400">방향 판단 근거를 기록합니다. 등록 대상 자체는 서버 허용 목록으로 제한됩니다.</span>
        </label>
      </div>

      {needsCustomer && (
        <ReferenceSection title="거래처 후보 검색 및 선택" search={customerSearch} onSearch={setCustomerSearch}>
          <Select value={text(draft.customer_id)} disabled={!canEdit} onChange={(e) => set('customer_id', numberOrNull(e.target.value))} aria-label="거래처 선택">
            <option value="">거래처를 선택해주세요</option>
            {(customersQ.data?.items ?? []).map((c: Customer) => (
              <option key={c.id} value={c.id}>{c.name}{c.biz_no ? ` · ${c.biz_no}` : ''}{c.relation ? ` · ${c.relation}` : ''}</option>
            ))}
          </Select>
          <CandidateNote candidate={mapping?.candidates?.customer} />
        </ReferenceSection>
      )}

      {target === 'b2b_expense' && (
        <label className="block text-sm">
          <span className="mb-1 block font-medium text-slate-700">경비 분류</span>
          <Select value={text(draft.category_id)} disabled={!canEdit} onChange={(e) => set('category_id', numberOrNull(e.target.value))}>
            <option value="">분류를 선택해주세요</option>
            {(expenseCategoriesQ.data ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
          </Select>
          <CandidateNote candidate={mapping?.candidates?.expense_category} />
        </label>
      )}

      {needsAccount && (
        <div className="grid gap-4 md:grid-cols-2">
          <label className="block text-sm">
            <span className="mb-1 block font-medium text-slate-700">계좌·카드 선택</span>
            <Select value={text(draft.account_id)} disabled={!canEdit} onChange={(e) => set('account_id', numberOrNull(e.target.value))}>
              <option value="">계좌를 선택해주세요</option>
              {(accountsQ.data ?? []).map((a) => <option key={a.id} value={a.id}>{a.name} · {a.type} · 잔액 {a.balance}</option>)}
            </Select>
            <CandidateNote candidate={mapping?.candidates?.account} />
          </label>
          <label className="block text-sm">
            <span className="mb-1 block font-medium text-slate-700">개인 분류</span>
            <Select value={text(draft.category_id)} disabled={!canEdit} onChange={(e) => set('category_id', numberOrNull(e.target.value))}>
              <option value="">분류를 선택해주세요</option>
              {(personalCategoriesQ.data ?? []).filter((c) => c.type === (text(draft.type) || 'expense')).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
            <CandidateNote candidate={mapping?.candidates?.personal_category} />
          </label>
        </div>
      )}

      {needsPurchase && (
        <label className="block text-sm">
          <span className="mb-1 block font-medium text-slate-700">연결할 기존 발주</span>
          <Select value={text(draft.purchase_id)} disabled={!canEdit} onChange={(e) => set('purchase_id', numberOrNull(e.target.value))}>
            <option value="">발주를 선택해주세요</option>
            {(purchasesQ.data?.items ?? []).filter((p) => ['ordered', 'partially_received'].includes(p.status)).map((p) => (
              <option key={p.id} value={p.id}>{p.doc_no} · {p.supplier_name ?? '공급업체'} · {p.status}</option>
            ))}
          </Select>
          <CandidateNote candidate={mapping?.candidates?.purchase} />
        </label>
      )}

      {needsItems && (
        <ItemsEditor
          target={target}
          rows={asRows(draft.items)}
          onChange={(rows) => set('items', rows)}
          products={productsQ.data?.items ?? []}
          productSearch={productSearch}
          onProductSearch={setProductSearch}
          purchaseId={typeof draft.purchase_id === 'number' ? draft.purchase_id : Number(draft.purchase_id || 0) || undefined}
          canEdit={canEdit}
        />
      )}

      {target === 'b2c_document' && (
        <div className="grid gap-4 md:grid-cols-2">
          {input('title', '문서 제목')}
          {input('doc_category', '문서 분류')}
          <label className="block text-sm md:col-span-2">
            <span className="mb-1 block font-medium text-slate-700">태그(쉼표로 구분)</span>
            <Input
              value={Array.isArray(draft.tags) ? (draft.tags as unknown[]).map(String).join(', ') : text(draft.tags)}
              disabled={!canEdit}
              onChange={(e) => set('tags', e.target.value.split(',').map((x) => x.trim()).filter(Boolean))}
            />
          </label>
        </div>
      )}

      <label className="block text-sm">
        <span className="mb-1 block font-medium text-slate-700">{target === 'b2c_document' ? '문서 설명' : '메모'}</span>
        <textarea
          className="min-h-20 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 disabled:bg-slate-50"
          value={text(target === 'b2c_document' ? draft.description : draft.memo)}
          disabled={!canEdit}
          onChange={(e) => set(target === 'b2c_document' ? 'description' : 'memo', e.target.value)}
        />
      </label>
      {isB2B && ['b2b_purchase_draft', 'b2b_sale_quote_draft'].includes(target) && (
        <p className="text-xs text-slate-400">
          서버 채번(doc_no)과 공급가·부가세·합계는 사용자 수정 대상으로 노출하지 않습니다. 최종 금액은 등록 시 기존 업무 서비스가 품목 기준으로 재계산합니다.
        </p>
      )}
    </div>
  )
}

function ReferenceSection({ title, search, onSearch, children }: {
  title: string
  search: string
  onSearch: (v: string) => void
  children: React.ReactNode
}) {
  return (
    <div className="rounded-lg border border-slate-200 p-3">
      <div className="mb-2 flex items-center justify-between gap-2">
        <h4 className="text-sm font-medium text-slate-700">{title}</h4>
        <Input className="max-w-52" value={search} onChange={(e) => onSearch(e.target.value)} placeholder="후보 검색" />
      </div>
      {children}
    </div>
  )
}

function CandidateNote({ candidate }: { candidate?: { status?: string; reasons?: string[]; matched?: Record<string, unknown> | null } }) {
  if (!candidate) return null
  const reasons = candidate.reasons ?? []
  return (
    <div className="mt-2 rounded bg-slate-50 p-2 text-xs text-slate-600">
      AI 후보 상태: {candidate.status ?? '-'}
      {candidate.matched?.name ? ` · ${String(candidate.matched.name)}` : ''}
      {reasons.length > 0 && <div className="mt-1 text-amber-700">{reasons.join(' / ')}</div>}
    </div>
  )
}

function ItemsEditor({ target, rows, onChange, products, productSearch, onProductSearch, purchaseId, canEdit }: {
  target: string
  rows: ItemRow[]
  onChange: (rows: ItemRow[]) => void
  products: Product[]
  productSearch: string
  onProductSearch: (v: string) => void
  purchaseId?: number
  canEdit: boolean
}) {
  const isReceipt = target === 'b2b_purchase_receipt_candidate'
  const purchaseQ = useQuery({
    queryKey: ['review-purchase-items', purchaseId],
    queryFn: () => getPurchase(purchaseId!),
    enabled: isReceipt && !!purchaseId,
  })

  const update = (idx: number, key: string, value: unknown) => {
    const next = rows.map((r, i) => i === idx ? { ...r, [key]: value } : r)
    onChange(next)
  }
  const add = () => {
    onChange([...rows, isReceipt ? { purchase_item_id: null, quantity: '' } : { product_id: null, description: '', quantity: '', unit_price: '' }])
  }
  const remove = (idx: number) => onChange(rows.filter((_, i) => i !== idx))

  return (
    <div className="rounded-lg border border-slate-200 p-3">
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h4 className="text-sm font-medium text-slate-700">다중 품목 편집</h4>
        {!isReceipt && <Input className="max-w-52" value={productSearch} onChange={(e) => onProductSearch(e.target.value)} placeholder="상품 후보 검색" />}
      </div>
      {rows.length === 0 && <EmptyState message="품목이 없습니다" />}
      {rows.length > 0 && (
        <div className="space-y-2">
          {rows.map((row, idx) => (
            <div key={idx} className="grid gap-2 rounded-lg bg-slate-50 p-3 md:grid-cols-[1.4fr_2fr_1fr_1fr_auto]">
              {isReceipt ? (
                <label className="text-xs text-slate-500">
                  발주 품목
                  <Select value={text(row.purchase_item_id)} disabled={!canEdit} onChange={(e) => update(idx, 'purchase_item_id', numberOrNull(e.target.value))}>
                    <option value="">선택</option>
                    {(purchaseQ.data?.items ?? []).map((it) => (
                      <option key={it.id} value={it.id}>{it.description ?? '품목'} · 잔여 {it.remaining_qty ?? '-'}</option>
                    ))}
                  </Select>
                </label>
              ) : (
                <label className="text-xs text-slate-500">
                  상품 후보
                  <Select value={text(row.product_id)} disabled={!canEdit} onChange={(e) => update(idx, 'product_id', numberOrNull(e.target.value))}>
                    <option value="">선택</option>
                    {products.map((p) => <option key={p.id} value={p.id}>{p.sku} · {p.name}</option>)}
                  </Select>
                </label>
              )}
              {!isReceipt && (
                <label className="text-xs text-slate-500">
                  품목 설명
                  <Input value={text(row.description)} disabled={!canEdit} onChange={(e) => update(idx, 'description', e.target.value)} />
                </label>
              )}
              <label className="text-xs text-slate-500">
                수량
                <Input value={text(row.quantity ?? row.qty)} disabled={!canEdit} onChange={(e) => update(idx, 'quantity', e.target.value)} />
              </label>
              {!isReceipt && (
                <label className="text-xs text-slate-500">
                  단가
                  <Input value={text(row.unit_price)} disabled={!canEdit} onChange={(e) => update(idx, 'unit_price', e.target.value)} />
                </label>
              )}
              <div className="flex items-end">
                <Button type="button" variant="secondary" disabled={!canEdit} onClick={() => remove(idx)}>삭제</Button>
              </div>
            </div>
          ))}
        </div>
      )}
      <div className="mt-3 flex items-center justify-between">
        <Button type="button" variant="secondary" disabled={!canEdit} onClick={add}>품목 추가</Button>
        {isReceipt && !purchaseQ.data && <span className="text-xs text-amber-700">발주를 선택하면 발주 품목과 잔여 수량을 불러옵니다.</span>}
      </div>
    </div>
  )
}

function SourceComparison({ detail, mapping }: { detail: ReviewDetail; mapping?: MappingDetail }) {
  const fileQ = useQuery({
    queryKey: ['review-file', detail.uploaded_file_id],
    queryFn: () => getFile(detail.uploaded_file_id),
  })
  const ocrQ = useQuery({
    queryKey: ['review-ocr', detail.source.ocr_job_id],
    queryFn: () => getOcrJob(detail.source.ocr_job_id!),
    enabled: !!detail.source.ocr_job_id,
  })
  const analysisQ = useQuery({
    queryKey: ['review-analysis', detail.ai_analysis_id],
    queryFn: () => getAnalysisResult(detail.ai_analysis_id),
  })
  const [downloadError, setDownloadError] = useState('')

  const download = async () => {
    try {
      setDownloadError('')
      await downloadAuthenticated(fileDownloadPath(detail.uploaded_file_id), detail.source.file_name ?? `document-${detail.uploaded_file_id}`)
    } catch (e) {
      setDownloadError(toUserMessage(e))
    }
  }

  return (
    <Card title="원본 문서·OCR 원문·AI 근거 비교" actions={<Button variant="secondary" onClick={download}>인증된 파일 다운로드</Button>}>
      {downloadError && <p className="mb-2 text-sm text-red-600">{downloadError}</p>}
      <div className="grid gap-4 xl:grid-cols-2">
        <div>
          <h4 className="mb-2 text-sm font-medium text-slate-700">원본 문서</h4>
          {fileQ.isLoading && <Spinner />}
          {fileQ.data && ['png', 'jpg', 'jpeg'].includes(fileQ.data.extension) ? (
            <AuthenticatedImage fileId={detail.uploaded_file_id} alt={detail.source.file_name ?? '원본 문서'} />
          ) : (
            <div className="rounded-lg border border-slate-200 bg-slate-50 p-6 text-sm text-slate-600">
              PDF 또는 미리보기 미지원 파일입니다. 서버 정책상 PDF는 인증된 다운로드로 확인합니다.
            </div>
          )}
        </div>
        <div className="space-y-3">
          <div>
            <h4 className="mb-2 text-sm font-medium text-slate-700">OCR 원문</h4>
            <pre className="max-h-64 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-slate-50 p-3 text-xs text-slate-700">
              {ocrQ.data?.full_text || 'OCR 원문을 불러오지 못했거나 아직 없습니다'}
            </pre>
          </div>
          <div>
            <h4 className="mb-2 text-sm font-medium text-slate-700">AI 추출값 및 원문 근거</h4>
            <div className="max-h-64 space-y-2 overflow-auto">
              {Object.entries(analysisQ.data?.evidence ?? {}).map(([field, ev]) => (
                <div key={field} className="rounded-lg bg-slate-50 p-2 text-xs">
                  <div className="font-medium text-slate-700">{field}: {text(analysisQ.data?.extracted?.[field as keyof typeof analysisQ.data.extracted]) || '-'}</div>
                  <div className="mt-1 whitespace-pre-wrap break-words text-slate-500">{text(ev?.raw ?? ev)}</div>
                </div>
              ))}
              {!analysisQ.data && <p className="text-xs text-slate-400">분석 결과를 불러오는 중입니다.</p>}
            </div>
          </div>
          {mapping?.duplicates?.review_required && (
            <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-800">
              중복 문서 경고: {mapping.duplicates.summary || '기존 문서·업무와 중복 가능성이 있습니다'}
            </p>
          )}
        </div>
      </div>
    </Card>
  )
}

function AuthenticatedImage({ fileId, alt }: { fileId: number; alt: string }) {
  const [url, setUrl] = useState<string>()
  const [error, setError] = useState('')
  useEffect(() => {
    let cancelled = false
    let objectUrl: string | undefined
    ;(async () => {
      try {
        const { accessToken } = useAuthStore.getState()
        const ws = useWorkspaceStore.getState().currentWorkspaceId
        const headers: Record<string, string> = {}
        if (accessToken) headers.Authorization = `Bearer ${accessToken}`
        if (ws) headers['X-Workspace-Id'] = String(ws)
        const res = await fetch(`${env.apiBaseUrl}${filePreviewPath(fileId)}`, { headers })
        if (!res.ok) throw new Error(`미리보기 실패(${res.status})`)
        const blob = await res.blob()
        if (cancelled) return
        objectUrl = URL.createObjectURL(blob)
        setUrl(objectUrl)
      } catch (e) {
        if (!cancelled) setError(toUserMessage(e))
      }
    })()
    return () => {
      cancelled = true
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [fileId])
  if (error) return <ErrorState message={error} />
  if (!url) return <Spinner />
  return <img src={url} alt={alt} className="max-h-[420px] w-auto max-w-full rounded-lg border border-slate-200 object-contain" />
}

function OriginalComparison({ detail, draft }: { detail: ReviewDetail; draft: Draft }) {
  const rows = Object.entries(detail.source.mapping_result ?? {}).map(([field, spec]) => {
    const original = typeof spec === 'object' && spec !== null && 'value' in (spec as Record<string, unknown>)
      ? (spec as Record<string, unknown>).value
      : spec
    return { field, original, current: draft[field] }
  })
  if (!rows.length) return <EmptyState message="원본 매핑 데이터가 없습니다" />
  return (
    <DataTable
      rows={rows}
      columns={[
        { key: 'field', label: '필드' },
        { key: 'original', label: '원본 AI·매핑값', render: (r) => <span className="break-all">{text(r.original) || '-'}</span> },
        {
          key: 'current', label: '현재 검토값', render: (r) => (
            <span className={`break-all ${sameValue(r.original, r.current) ? '' : 'font-medium text-blue-700'}`}>{text(r.current) || '-'}</span>
          ),
        },
        { key: 'changed', label: '상태', render: (r) => sameValue(r.original, r.current) ? '원본 유지' : '사용자 수정' },
      ]}
    />
  )
}