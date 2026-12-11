/** 업무 실행 제안 카드 — 승인 시스템 및 5단계-5 실제 실행 UI.
 *
 * - 서버 검증 결과·금액 계산·영향 미리보기 표시
 * - 사용자 수정(낙관적 잠금 — 버전 충돌 시 안내)
 * - 명시적 승인·반려·취소 — 승인해도 실제 업무는 실행되지 않음을 항상 표시
 * - 승인 후 별도 실행 확인, 실행 결과 연결, 네트워크 유실 시 기존 결과 재조회
 */
import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'

import {
  approveProposal,
  cancelProposal,
  editProposal,
  executeProposal,
  getProposal,
  getProposalExecution,
  rejectProposal,
} from '@/api/assistant'
import { ApiError } from '@/api/errors'
import { Button, ConfirmDialog, ErrorState, Field, Input, Spinner, toast } from '@/components/ui'
import { formatKRW } from '@/lib/format'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'

const STATUS_LABELS: Record<string, { label: string; cls: string }> = {
  draft: { label: '초안', cls: 'bg-slate-100 text-slate-600' },
  needs_info: { label: '추가 정보 필요', cls: 'bg-amber-50 text-amber-700' },
  validation_failed: { label: '검증 실패', cls: 'bg-red-50 text-red-700' },
  review_ready: { label: '검토 가능', cls: 'bg-blue-50 text-blue-700' },
  pending_approval: { label: '승인 대기', cls: 'bg-blue-50 text-blue-700' },
  approved: { label: '승인 완료(미실행)', cls: 'bg-emerald-50 text-emerald-700' },
  rejected: { label: '반려됨', cls: 'bg-red-50 text-red-700' },
  cancelled: { label: '취소됨', cls: 'bg-slate-100 text-slate-500' },
  expired: { label: '만료됨', cls: 'bg-slate-100 text-slate-500' },
  execution_pending: { label: '실행 대기', cls: 'bg-purple-50 text-purple-700' },
  executing: { label: '실행 중', cls: 'bg-purple-50 text-purple-700' },
  executed: { label: '실행 완료', cls: 'bg-emerald-100 text-emerald-800' },
  execution_failed: { label: '실행 실패', cls: 'bg-red-50 text-red-700' },
}

const ACTION_LABELS: Record<string, string> = {
  b2b_create_customer: '거래처 등록 제안',
  b2b_create_product: '상품 등록 제안',
  b2b_create_expense: '기업 경비 등록 제안',
  b2b_create_purchase_draft: '매입 발주 초안 제안',
  b2b_create_sale_quote: '매출 견적 초안 제안',
  b2c_create_income: '개인 수입 등록 제안',
  b2c_create_expense: '개인 지출 등록 제안',
  b2c_create_schedule: '일정 등록 제안',
  b2c_create_todo: '할 일 등록 제안',
}

const FIELD_LABELS: Record<string, string> = {
  name: '이름', type: '유형', relation: '거래 관계', biz_no: '사업자번호', ceo: '대표자', email: '이메일', phone: '연락처',
  address: '주소', sku: '품목 코드', category: '분류', unit: '단위', price: '단가', cost: '원가', description: '설명',
  safety_stock: '안전 재고', expense_date: '지출일', amount: '금액', payee: '지급처', memo: '메모',
  txn_date: '거래일', payment_method: '결제 수단',
  title: '제목', start_at: '시작', end_at: '종료', all_day: '종일',
  due_date: '기한', priority: '우선순위',
  customer_id: '거래처', order_date: '발주일', expected_date: '입고 예정일',
  issue_date: '견적일', due_date2: '만기일', category_id: '분류', account_id: '계좌',
}

function fieldLabel(key: string): string {
  return FIELD_LABELS[key] ?? key
}

/** 수정 가능한 스칼라 필드 — items 등 복합 구조는 읽기 전용 표시 */
function editableScalarKeys(payload: Record<string, unknown>): string[] {
  return Object.keys(payload).filter((k) => {
    const v = payload[k]
    if (k.endsWith('_name')) return false // 이름 매칭 필드는 서버 해석 결과로 대체됨
    return v === null || ['string', 'number', 'boolean'].includes(typeof v)
  })
}

export default function ProposalCard({ proposalId }: { proposalId: number }) {
  const { current } = useCurrentWorkspace()
  const wsId = current?.id
  const queryClient = useQueryClient()
  const [editing, setEditing] = useState(false)
  const [editValues, setEditValues] = useState<Record<string, string>>({})
  const [confirmKind, setConfirmKind] = useState<'approve' | 'reject' | 'cancel' | 'execute' | null>(null)

  const query = useQuery({
    queryKey: ['assistant', wsId, 'proposal', proposalId],
    queryFn: () => getProposal(proposalId),
    enabled: !!wsId,
  })
  const proposal = query.data
  const executionQuery = useQuery({
    queryKey: ['assistant', wsId, 'execution', proposalId],
    queryFn: () => getProposalExecution(proposalId),
    enabled: !!wsId && !!proposal && ['executing', 'executed', 'execution_failed'].includes(proposal.status),
    retry: false,
  })
  const execution = executionQuery.data

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['assistant', wsId, 'proposal', proposalId] })
    queryClient.invalidateQueries({ queryKey: ['assistant', wsId, 'execution', proposalId] })
  }
  const invalidateBusinessCaches = (recordType?: string | null) => {
    const keysByType: Record<string, string[]> = {
      customer: ['customers'],
      product: ['products', 'inventory'],
      expense: ['expenses', 'expense-summary'],
      purchase: ['purchases', 'inventory'],
      sale: ['sales', 'receivables', 'inventory'],
      personal_transaction: ['personal-transactions', 'personal-accounts', 'personal-analytics'],
      personal_schedule: ['personal-schedules'],
      personal_todo: ['personal-todos'],
    }
    for (const key of keysByType[recordType ?? ''] ?? []) {
      queryClient.invalidateQueries({ queryKey: [key, wsId] })
    }
    queryClient.invalidateQueries({ queryKey: [String(wsId)] }) // 홈 포함 워크스페이스 요약 캐시
    queryClient.invalidateQueries({ queryKey: ['assistant', wsId, 'conversations'] })
  }
  const onError = (err: unknown) => {
    const msg = err instanceof Error ? err.message : String(err)
    if (msg.includes('VERSION_CONFLICT') || msg.includes('409')) {
      toast.error('다른 사용자가 먼저 수정했습니다. 최신 내용을 불러옵니다.')
      invalidate()
      setEditing(false)
    } else {
      toast.error(`처리 실패: ${msg.slice(0, 120)}`)
    }
  }

  const editMutation = useMutation({
    mutationFn: () => {
      const edits: Record<string, unknown> = {}
      for (const [key, raw] of Object.entries(editValues)) {
        if (raw === '') continue
        const orig = proposal?.payload_json[key]
        if (typeof orig === 'number') edits[key] = Number(raw)
        else if (typeof orig === 'boolean') edits[key] = raw === 'true'
        else edits[key] = raw
      }
      return editProposal(proposalId, { edits, expected_version: proposal!.version, edit_reason: '화면 수정' })
    },
    onSuccess: () => {
      toast.success('수정이 반영되고 서버에서 다시 검증했습니다.')
      setEditing(false)
      setEditValues({})
      invalidate()
    },
    onError,
  })
  // 후보 선택 — 사용자가 명시적으로 고른 후보의 id만 해당 필드에 반영(임의 선택 없음).
  // 승인된 제안을 수정하면 서버의 기존 승인 무효화 정책이 그대로 적용된다.
  const candidateMutation = useMutation({
    mutationFn: ({ field, id }: { field: string; id: number }) =>
      editProposal(proposalId, { edits: { [field]: id }, expected_version: proposal!.version, edit_reason: '후보 선택' }),
    onSuccess: () => {
      toast.success('선택한 항목을 반영하고 서버에서 다시 검증했습니다.')
      invalidate()
    },
    onError,
  })

  const approveMutation = useMutation({
    mutationFn: () => approveProposal(proposalId, { expected_version: proposal!.version }),
    onSuccess: () => {
      toast.success('업무 실행 제안이 승인되었습니다. 실제 업무는 아직 실행되지 않았습니다.')
      invalidate()
    },
    onError,
  })
  const rejectMutation = useMutation({
    mutationFn: () => rejectProposal(proposalId, {}),
    onSuccess: invalidate,
    onError,
  })
  const cancelMutation = useMutation({
    mutationFn: () => cancelProposal(proposalId),
    onSuccess: invalidate,
    onError,
  })
  const executeMutation = useMutation({
    mutationFn: () => executeProposal(
      proposalId,
      { expected_version: proposal!.version, confirm: true },
      `assistant-ui-${proposalId}`,
    ),
    onSuccess: (result) => {
      if (result.status === 'completed') {
        toast.success('실제 업무가 등록되었습니다. 관련 업무 화면을 갱신했습니다.')
      } else {
        toast.info('실행 상태를 확인했습니다.')
      }
      invalidate()
      invalidateBusinessCaches(result.result_record_type)
    },
    onError: async (err) => {
      if (err instanceof ApiError && err.status === 0) {
        try {
          const existing = await queryClient.fetchQuery({
            queryKey: ['assistant', wsId, 'execution', proposalId],
            queryFn: () => getProposalExecution(proposalId),
          })
          invalidate()
          if (existing.status === 'completed') {
            toast.info('응답은 유실됐지만 실제 실행은 완료되어 있었습니다. 기존 결과를 표시합니다.')
            invalidateBusinessCaches(existing.result_record_type)
            return
          }
          if (existing.status === 'failed') {
            toast.error(`실행이 실패로 기록되었습니다: ${existing.error_detail ?? existing.error_code ?? '원인 확인 필요'}`)
            return
          }
          toast.error('실행 응답이 유실되었습니다. 실행 중 상태입니다. 잠시 후 결과를 다시 확인해주세요.')
          return
        } catch {
          toast.error('실행 응답이 유실되었고 결과도 아직 확인되지 않습니다. 새 요청을 만들지 말고 같은 실행 버튼으로 다시 시도해주세요.')
          return
        }
      }
      onError(err)
      invalidate()
    },
  })

  const scalarKeys = useMemo(
    () => (proposal ? editableScalarKeys(proposal.payload_json).filter((k) => k !== 'id') : []),
    [proposal],
  )

  if (query.isLoading) return <div className="mt-2 rounded-lg border border-slate-200 bg-white p-3"><Spinner /></div>
  if (query.isError) return <div className="mt-2"><ErrorState error={query.error} onRetry={() => query.refetch()} /></div>
  if (!proposal) return null

  const st = STATUS_LABELS[proposal.status] ?? { label: proposal.status, cls: 'bg-slate-100 text-slate-600' }
  const terminal = ['approved', 'rejected', 'cancelled', 'expired', 'executing', 'executed', 'execution_failed'].includes(proposal.status)
  const validation = proposal.validation_json ?? {}
  const preview = proposal.preview_json ?? {}
  const amounts = preview.amounts
  const busy = editMutation.isPending || approveMutation.isPending || rejectMutation.isPending || cancelMutation.isPending || executeMutation.isPending || candidateMutation.isPending

  return (
    <div className="mt-2 min-w-0 rounded-xl border border-indigo-200 bg-indigo-50/40 p-3" data-testid="proposal-card">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <span className="text-sm font-semibold text-slate-800">{ACTION_LABELS[proposal.action_type] ?? proposal.action_type}</span>
          <span className={`rounded-full px-2 py-0.5 text-[11px] ${st.cls}`}>{st.label}</span>
          {proposal.risk_level === 'medium' && (
            <span className="rounded-full bg-amber-100 px-2 py-0.5 text-[10px] text-amber-700">금액 발생</span>
          )}
        </div>
        <span className="text-[10px] text-slate-400">버전 {proposal.version} · 제안 #{proposal.id}</span>
      </div>

      {preview.summary && <p className="mt-2 text-sm text-slate-700">{preview.summary}</p>}
      {preview.effects && preview.effects.length > 0 && (
        <ul className="mt-1 list-inside list-disc text-xs text-slate-600">
          {preview.effects.map((e, i) => <li key={i}>{e}</li>)}
        </ul>
      )}
      {preview.cautions && preview.cautions.length > 0 && (
        <ul className="mt-1 list-inside list-disc text-xs text-amber-700">
          {preview.cautions.map((c, i) => <li key={i}>{c}</li>)}
        </ul>
      )}

      {amounts && (
        <div className="mt-2 overflow-hidden rounded-lg border border-slate-200 bg-white">
          <table className="w-full text-xs">
            <thead>
              <tr className="bg-slate-50 text-slate-500">
                <th className="px-2 py-1 text-left">품목</th>
                <th className="px-2 py-1 text-right">수량</th>
                <th className="px-2 py-1 text-right">단가</th>
                <th className="px-2 py-1 text-right">금액</th>
              </tr>
            </thead>
            <tbody>
              {(amounts.lines ?? []).map((line, i) => (
                <tr key={i} className="border-t border-slate-100">
                  <td className="px-2 py-1">{line.product_name ?? line.description ?? `품목 ${i + 1}`}</td>
                  <td className="px-2 py-1 text-right">{line.qty}</td>
                  <td className="px-2 py-1 text-right">{formatKRW(line.unit_price)}</td>
                  <td className="px-2 py-1 text-right">{formatKRW(line.amount)}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="border-t border-slate-200 bg-slate-50">
                <td colSpan={3} className="px-2 py-1 text-right text-slate-500">공급가액</td>
                <td className="px-2 py-1 text-right font-medium">{formatKRW(amounts.supply_amount ?? 0)}</td>
              </tr>
              <tr className="bg-slate-50">
                <td colSpan={3} className="px-2 py-1 text-right text-slate-500">부가세(10%)</td>
                <td className="px-2 py-1 text-right font-medium">{formatKRW(amounts.tax_amount ?? 0)}</td>
              </tr>
              <tr className="border-t border-slate-200 bg-slate-100">
                <td colSpan={3} className="px-2 py-1 text-right font-semibold">총액(서버 계산)</td>
                <td className="px-2 py-1 text-right font-bold text-blue-700">{formatKRW(amounts.total_amount ?? 0)}</td>
              </tr>
            </tfoot>
          </table>
        </div>
      )}

      {validation.errors && validation.errors.length > 0 && (
        <div className="mt-2 rounded-lg bg-red-50 px-3 py-2 text-xs text-red-700">
          {validation.errors.map((e, i) => <p key={i}>· {e.message}</p>)}
        </div>
      )}
      {validation.confirmations && validation.confirmations.length > 0 && (
        <div className="mt-2 rounded-lg bg-amber-50 px-3 py-2 text-xs text-amber-800">
          {validation.confirmations.map((c, i) => (
            <div key={i} className="mt-1 first:mt-0">
              <p>· {c.message}</p>
              {c.candidates.length > 0 && (
                <div className="mt-1 flex flex-wrap gap-1.5" role="group" aria-label={`${c.label ?? c.field} 후보`}>
                  {c.candidates.map((cd) => (
                    <button
                      key={cd.id}
                      type="button"
                      disabled={busy || terminal}
                      onClick={() => candidateMutation.mutate({ field: c.field, id: cd.id })}
                      className="rounded-full border border-amber-300 bg-white px-2.5 py-1 text-[11px] text-amber-800 transition-colors hover:bg-amber-100 disabled:opacity-50"
                    >
                      {cd.name}{cd.biz_no ? ` (${cd.biz_no})` : ''}{cd.sku ? ` [${cd.sku}]` : ''} 선택
                    </button>
                  ))}
                </div>
              )}
            </div>
          ))}
          <p className="mt-1.5 text-[10px] text-amber-600">
            후보를 선택하면 해당 항목만 제안에 반영하고 서버가 다시 검증합니다 — 첫 번째 항목이 임의 선택되지 않습니다.
          </p>
        </div>
      )}

      {/* 값 표시·수정 */}
      <div className="mt-2 grid gap-2 rounded-lg bg-white p-3 sm:grid-cols-2">
        {scalarKeys.map((key) => {
          const value = proposal.payload_json[key]
          if (editing) {
            return (
              <Field key={key} label={fieldLabel(key)}>
                <Input
                  value={editValues[key] ?? (value === null || value === undefined ? '' : String(value))}
                  onChange={(e) => setEditValues((v) => ({ ...v, [key]: e.target.value }))}
                  aria-label={`${fieldLabel(key)} 수정`}
                />
              </Field>
            )
          }
          return (
            <div key={key} className="text-xs">
              <span className="text-slate-400">{fieldLabel(key)}</span>
              <div className="mt-0.5 font-medium text-slate-700">
                {value === null || value === undefined || value === '' ? <span className="text-slate-300">미입력</span> : String(value)}
              </div>
            </div>
          )
        })}
        {Array.isArray(proposal.payload_json.items) && (
          <div className="text-xs sm:col-span-2">
            <span className="text-slate-400">품목 {(proposal.payload_json.items as Record<string, unknown>[]).length}건</span>
            <div className="mt-1 overflow-x-auto rounded-lg border border-slate-200">
              <table className="min-w-full text-xs">
                <thead>
                  <tr className="bg-slate-50 text-slate-500">
                    <th className="px-2 py-1 text-left font-medium">상품</th>
                    <th className="px-2 py-1 text-right font-medium">수량</th>
                    <th className="px-2 py-1 text-right font-medium">단가</th>
                  </tr>
                </thead>
                <tbody>
                  {(proposal.payload_json.items as Record<string, unknown>[]).map((item, idx) => (
                    <tr key={idx} className="border-t border-slate-100">
                      <td className="px-2 py-1 text-slate-700">
                        {String(item.product_name ?? item.product_id ?? item.name ?? `품목 ${idx + 1}`)}
                      </td>
                      <td className="px-2 py-1 text-right text-slate-700">
                        {item.qty != null ? Number(item.qty).toLocaleString('ko-KR') : <span className="text-amber-600">미입력</span>}
                      </td>
                      <td className="px-2 py-1 text-right text-slate-700">
                        {item.unit_price != null ? `${Number(item.unit_price).toLocaleString('ko-KR')}원` : <span className="text-amber-600">미입력</span>}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <p className="mt-0.5 text-[10px] text-slate-400">개별 품목 수정은 실행 단계 전 상세 화면에서 지원 예정 — 수량·단가가 비어 있으면 확인 요청에 표시됩니다.</p>
          </div>
        )}
      </div>

      {['approved', 'executing', 'executed', 'execution_failed'].includes(proposal.status) && (
        <div className={`mt-2 rounded-lg px-3 py-2 text-xs ${
          proposal.status === 'executed' ? 'bg-emerald-50 text-emerald-800'
            : proposal.status === 'execution_failed' ? 'bg-red-50 text-red-700'
              : proposal.status === 'executing' ? 'bg-purple-50 text-purple-700'
                : 'bg-emerald-50 text-emerald-800'
        }`}>
          {proposal.status === 'approved' && (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="font-medium">업무 실행 제안이 승인되었습니다. 실제 업무는 아직 실행되지 않았습니다.</div>
                <div className="mt-0.5 text-emerald-700">실행 버튼을 누르고 별도 확인을 완료해야만 실제 업무 데이터가 생성됩니다.</div>
              </div>
              <Button className="px-3 py-1 text-xs" disabled={busy} onClick={() => setConfirmKind('execute')}>
                {executeMutation.isPending ? '실행 요청 중…' : '실제 업무 실행'}
              </Button>
            </div>
          )}
          {proposal.status === 'executing' && (
            <div className="flex items-center gap-2 font-medium">
              <span className="h-3 w-3 animate-spin rounded-full border border-purple-300 border-t-purple-700" />
              실제 업무를 실행 중입니다. 모달을 닫거나 페이지를 이동해도 실행 취소를 의미하지 않습니다.
            </div>
          )}
          {proposal.status === 'executed' && (
            <div>
              <div className="font-medium">실제 업무 등록이 완료되었습니다.</div>
              {execution?.result_record_id && (
                <div className="mt-1 text-emerald-700">
                  생성된 업무: {execution.result_record_type} #{execution.result_record_id}
                  {execution.result_json?.total_amount != null && ` · 총액 ${formatKRW(Number(execution.result_json.total_amount))}`}
                  {execution.result_json?.amount != null && ` · 금액 ${formatKRW(Number(execution.result_json.amount))}`}
                  {execution.result_json?.balance_after != null && ` · 실행 후 잔액 ${formatKRW(Number(execution.result_json.balance_after))}`}
                </div>
              )}
              {execution?.link_path && (
                <Link to={execution.link_path} className="mt-1 inline-block font-medium text-blue-700 underline hover:text-blue-900">
                  기존 업무 화면에서 확인 →
                </Link>
              )}
            </div>
          )}
          {proposal.status === 'execution_failed' && (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <div className="font-medium">실제 업무 실행이 실패했습니다. 업무 데이터는 롤백되었습니다.</div>
                <div className="mt-0.5">{execution?.error_detail ?? proposal.error_detail ?? '실패 사유를 확인해주세요.'}</div>
              </div>
              <Button variant="secondary" className="px-3 py-1 text-xs" disabled={busy} onClick={() => setConfirmKind('execute')}>
                {executeMutation.isPending ? '재시도 중…' : '같은 내용으로 안전하게 재시도'}
              </Button>
            </div>
          )}
        </div>
      )}
      {proposal.status === 'expired' && (
        <p className="mt-2 text-xs text-slate-500">제안이 만료되었습니다. 필요하면 새로 요청해주세요.</p>
      )}
      {proposal.user_edited_json && proposal.status !== 'approved' && !terminal && (
        <p className="mt-2 text-[11px] text-slate-400">사용자 수정이 반영된 상태입니다 — 수정으로 인해 기존 승인은 무효화됩니다.</p>
      )}

      {/* 액션 버튼 */}
      {!terminal && (
        <div className="mt-3 flex flex-wrap gap-2">
          {editing ? (
            <>
              <Button className="px-3 py-1 text-xs" disabled={busy || Object.keys(editValues).length === 0} onClick={() => editMutation.mutate()}>
                {editMutation.isPending ? '저장 중…' : '수정 저장·재검증'}
              </Button>
              <Button variant="secondary" className="px-3 py-1 text-xs" disabled={busy} onClick={() => { setEditing(false); setEditValues({}) }}>
                수정 취소
              </Button>
            </>
          ) : (
            <>
              <Button
                className="px-3 py-1 text-xs"
                disabled={busy || proposal.status !== 'pending_approval'}
                title={proposal.status !== 'pending_approval' ? '추가 정보·오류를 해결해야 승인할 수 있습니다' : undefined}
                onClick={() => setConfirmKind('approve')}
              >
                승인
              </Button>
              <Button variant="secondary" className="px-3 py-1 text-xs" disabled={busy} onClick={() => setEditing(true)}>
                수정
              </Button>
              <Button variant="secondary" className="px-3 py-1 text-xs" disabled={busy} onClick={() => setConfirmKind('reject')}>
                반려
              </Button>
              <Button variant="secondary" className="px-3 py-1 text-xs" disabled={busy} onClick={() => setConfirmKind('cancel')}>
                취소
              </Button>
            </>
          )}
        </div>
      )}
      {proposal.status === 'rejected' && proposal.reject_reason && (
        <p className="mt-2 text-xs text-red-600">반려 사유: {proposal.reject_reason}</p>
      )}

      <ConfirmDialog
        open={confirmKind === 'approve'}
        title="제안 승인"
        message="이 내용으로 업무 실행 제안을 승인하시겠습니까? 승인해도 실제 업무는 아직 실행되지 않으며, 실행은 다음 단계에서 별도 확인 후 진행됩니다."
        confirmLabel="승인"
        onConfirm={() => { setConfirmKind(null); approveMutation.mutate() }}
        onCancel={() => setConfirmKind(null)}
      />
      <ConfirmDialog
        open={confirmKind === 'execute'}
        title="실제 업무 실행 확인"
        message={`${ACTION_LABELS[proposal.action_type] ?? proposal.action_type}을(를) 실제 업무 데이터로 등록합니다.\n\n실행 영향: ${preview.summary ?? '승인된 업무 1건 생성'}${amounts?.total_amount != null ? ` · 총액 ${formatKRW(amounts.total_amount)}` : proposal.payload_json.amount != null ? ` · 금액 ${formatKRW(Number(proposal.payload_json.amount))}` : ''}\n승인 버전: v${proposal.version} · 제안 #${proposal.id}\n\n이 작업은 서버에 저장된 승인 데이터만 사용하며, 실행 결과는 기존 업무 화면에 반영됩니다. 계속하시겠습니까?`}
        confirmLabel={executeMutation.isPending ? '실행 중…' : proposal.status === 'execution_failed' ? '같은 내용으로 재시도' : '실제 업무 실행'}
        confirmDisabled={executeMutation.isPending}
        onConfirm={() => { setConfirmKind(null); executeMutation.mutate() }}
        onCancel={() => setConfirmKind(null)}
      />
      <ConfirmDialog
        open={confirmKind === 'reject'}
        title="제안 반려"
        message="이 제안을 반려하시겠습니까? 반려된 제안은 다시 승인할 수 없습니다."
        confirmLabel="반려"
        danger
        onConfirm={() => { setConfirmKind(null); rejectMutation.mutate() }}
        onCancel={() => setConfirmKind(null)}
      />
      <ConfirmDialog
        open={confirmKind === 'cancel'}
        title="제안 취소"
        message="이 제안을 취소하시겠습니까?"
        confirmLabel="취소"
        danger
        onConfirm={() => { setConfirmKind(null); cancelMutation.mutate() }}
        onCancel={() => setConfirmKind(null)}
      />
    </div>
  )
}
