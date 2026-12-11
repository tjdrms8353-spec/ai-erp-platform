/** 개인 계좌 관리 — 목록·등록·수정·비활성화. 카드는 부채 성격으로 자산 합계에서 분리 표시 */
import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { toUserMessage } from '@/api/errors'
import {
  balanceSummary, createAccount, listAccounts, updateAccount,
  type PersonalAccount,
} from '@/api/personal'
import {
  Button, ConfirmDialog, DataTable, ErrorState, Field, Input, Modal,
  Select, Spinner, toast,
} from '@/components/ui'
import { formatKRW } from '@/lib/format'
import { roleAtLeast } from '@/lib/menus'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'

const TYPE_LABEL: Record<string, string> = { cash: '현금', bank: '은행 계좌', card: '카드' }

interface FormState { name: string; type: string; initial_balance: string }
const emptyForm: FormState = { name: '', type: 'bank', initial_balance: '0' }

export default function AccountsPage() {
  const { current } = useCurrentWorkspace()
  const wsId = current?.id
  const canWrite = current ? roleAtLeast(current.role, 'member') : false
  const queryClient = useQueryClient()

  const [modal, setModal] = useState<{ mode: 'create' } | { mode: 'edit'; account: PersonalAccount } | null>(null)
  const [deactivating, setDeactivating] = useState<PersonalAccount | null>(null)
  const [form, setForm] = useState<FormState>(emptyForm)
  const [err, setErr] = useState('')
  const [showInactive, setShowInactive] = useState(false)

  const accountsQuery = useQuery({
    queryKey: ['personal-accounts', wsId],
    queryFn: listAccounts,
    enabled: !!wsId,
  })
  const summaryQuery = useQuery({
    queryKey: ['personal-accounts', wsId, 'balance-summary'],
    queryFn: balanceSummary,
    enabled: !!wsId,
  })

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['personal-accounts', wsId] })
    queryClient.invalidateQueries({ queryKey: [String(wsId)] }) // 홈 화면을 포함한 해당 워크스페이스 쿼리 전체 갱신
  }

  const saveMutation = useMutation({
    mutationFn: () => {
      if (modal?.mode === 'edit') {
        return updateAccount(modal.account.id, { name: form.name.trim() })
      }
      return createAccount({ name: form.name.trim(), type: form.type, initial_balance: form.initial_balance || '0' })
    },
    onSuccess: () => {
      toast.success(modal?.mode === 'edit' ? '계좌가 수정되었습니다' : '계좌가 등록되었습니다')
      setModal(null)
      invalidate()
    },
    onError: (e) => toast.error(toUserMessage(e)),
  })

  const deactivateMutation = useMutation({
    mutationFn: (account: PersonalAccount) => updateAccount(account.id, { is_active: false }),
    onSuccess: () => {
      toast.success('계좌가 비활성화되었습니다')
      setDeactivating(null)
      invalidate()
    },
    onError: (e) => {
      setDeactivating(null)
      toast.error(toUserMessage(e))
    },
  })

  function submit() {
    if (!form.name.trim()) { setErr('계좌명을 입력해주세요'); return }
    if (modal?.mode === 'create' && Number.isNaN(Number(form.initial_balance))) {
      setErr('초기 잔액은 숫자로 입력해주세요'); return
    }
    setErr('')
    if (!saveMutation.isPending) saveMutation.mutate()
  }

  const rows = useMemo(() => {
    const items = accountsQuery.data ?? []
    return showInactive ? items : items.filter((a) => a.is_active)
  }, [accountsQuery.data, showInactive])

  const inactiveCount = (accountsQuery.data ?? []).filter((a) => !a.is_active).length

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-800">계좌 관리</h1>
          <p className="mt-1 text-sm text-slate-500">개인 계좌와 카드를 등록하고 잔액을 확인합니다</p>
        </div>
        {canWrite && (
          <Button onClick={() => { setForm(emptyForm); setErr(''); setModal({ mode: 'create' }) }}>+ 계좌 등록</Button>
        )}
      </div>

      {/* 자산 요약 — 카드는 자산에서 분리 */}
      {summaryQuery.data && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
          <div className="rounded-lg border border-slate-200 bg-white p-3">
            <div className="text-xs text-slate-500">전체 자산(현금+은행)</div>
            <div className="mt-1 text-lg font-bold text-slate-800">{formatKRW(summaryQuery.data.asset_total)}</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-3">
            <div className="text-xs text-slate-500">현금</div>
            <div className="mt-1 text-lg font-semibold text-slate-700">{formatKRW(summaryQuery.data.by_type.cash ?? 0)}</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-3">
            <div className="text-xs text-slate-500">은행 계좌</div>
            <div className="mt-1 text-lg font-semibold text-slate-700">{formatKRW(summaryQuery.data.by_type.bank ?? 0)}</div>
          </div>
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3">
            <div className="text-xs text-amber-600">카드 사용액(부채)</div>
            <div className="mt-1 text-lg font-semibold text-amber-700">{formatKRW(String(Math.abs(Number(summaryQuery.data.card_balance_total))))}</div>
          </div>
        </div>
      )}

      {inactiveCount > 0 && (
        <label className="flex items-center gap-2 text-sm text-slate-600">
          <input type="checkbox" checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)} />
          비활성 계좌 표시 ({inactiveCount}개)
        </label>
      )}

      {accountsQuery.isLoading && <Spinner />}
      {accountsQuery.isError && <ErrorState error={accountsQuery.error} onRetry={() => accountsQuery.refetch()} />}
      {accountsQuery.data && (
        <DataTable
          columns={[
            { key: 'name', label: '계좌명', render: (r: PersonalAccount) => (
              <>
                <span className="font-medium text-slate-800">{r.name}</span>
                {!r.is_active && <span className="ml-1 rounded-full bg-slate-100 px-1.5 py-0.5 text-xs text-slate-500">비활성</span>}
              </>
            )},
            { key: 'type', label: '유형', render: (r: PersonalAccount) => TYPE_LABEL[r.type] ?? r.type },
            { key: 'initial_balance', label: '초기 잔액', className: 'text-right', render: (r: PersonalAccount) => formatKRW(r.initial_balance) },
            { key: 'balance', label: '현재 잔액', className: 'text-right', render: (r: PersonalAccount) => (
              r.type === 'card'
                ? <span className="font-medium text-amber-600">{formatKRW(String(Math.abs(Number(r.balance))))}</span>
                : <span className="font-medium">{formatKRW(r.balance)}</span>
            )},
            ...(canWrite ? [{
              key: 'actions', label: '작업', render: (r: PersonalAccount) => (
                <div className="flex gap-1">
                  <Button variant="secondary" className="px-2 py-1 text-xs"
                    onClick={() => {
                      setForm({ name: r.name, type: r.type, initial_balance: String(r.initial_balance) })
                      setErr('')
                      setModal({ mode: 'edit', account: r })
                    }}>수정</Button>
                  {r.is_active && (
                    <Button variant="danger" className="px-2 py-1 text-xs" onClick={() => setDeactivating(r)}>비활성화</Button>
                  )}
                </div>
              ),
            }] : []),
          ]}
          rows={rows}
          empty="등록된 계좌가 없습니다"
        />
      )}

      <Modal open={modal !== null} title={modal?.mode === 'edit' ? '계좌 수정' : '계좌 등록'}
        onClose={() => { if (!saveMutation.isPending) setModal(null) }}>
        <div className="space-y-3">
          {err && <p className="text-xs text-red-600">{err}</p>}
          <Field label="계좌명 *">
            <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="예: 생활비 통장" />
          </Field>
          {modal?.mode === 'create' && (
            <>
              <Field label="계좌 유형 *">
                <Select value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value })}>
                  <option value="bank">은행 계좌</option>
                  <option value="cash">현금</option>
                  <option value="card">카드</option>
                </Select>
              </Field>
              <Field label="초기 잔액" hint="등록 후에는 거래 내역으로만 잔액이 바뀝니다">
                <Input value={form.initial_balance} inputMode="decimal"
                  onChange={(e) => setForm({ ...form, initial_balance: e.target.value })} />
              </Field>
            </>
          )}
          {modal?.mode === 'edit' && (
            <p className="rounded-lg bg-slate-50 px-3 py-2 text-xs text-slate-500">
              초기 잔액과 현재 잔액은 직접 수정할 수 없습니다. 거래 등록·수정·취소로만 변경됩니다.
            </p>
          )}
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setModal(null)} disabled={saveMutation.isPending}>취소</Button>
            <Button onClick={submit} disabled={saveMutation.isPending}>
              {saveMutation.isPending ? '저장 중…' : '저장'}
            </Button>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={deactivating !== null}
        title="계좌 비활성화"
        message={`${deactivating?.name} 계좌를 비활성화하시겠습니까? 비활성 계좌는 신규 거래에 선택할 수 없습니다.`}
        confirmLabel="비활성화"
        danger
        onConfirm={() => deactivating && !deactivateMutation.isPending && deactivateMutation.mutate(deactivating)}
        onCancel={() => setDeactivating(null)}
      />
    </div>
  )
}
