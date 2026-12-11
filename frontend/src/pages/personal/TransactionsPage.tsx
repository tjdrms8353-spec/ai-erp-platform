/** 개인 수입·지출(가계부) — 목록·등록·수정·취소. 잔액은 서버 계산, 멱등키 적용 */
import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { toUserMessage } from '@/api/errors'
import {
  createTransaction, deleteTransaction, listAccounts, listCategories, listTransactions,
  updateTransaction, type PersonalAccount, type PersonalCategory, type PersonalTransaction,
} from '@/api/personal'
import {
  Button, ConfirmDialog, DataTable, ErrorState, Field, Input, Modal,
  Pagination, Select, Spinner, toast,
} from '@/components/ui'
import { formatDate, formatKRW } from '@/lib/format'
import { roleAtLeast } from '@/lib/menus'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'
import { newIdemKey } from '@/pages/SalesPage'

const PAGE_SIZE = 20

interface FormState {
  type: 'income' | 'expense'; account_id: string; category_id: string
  amount: string; txn_date: string; memo: string
}
const emptyForm: FormState = {
  type: 'expense', account_id: '', category_id: '', amount: '',
  txn_date: new Date().toISOString().slice(0, 10), memo: '',
}

export default function TransactionsPage() {
  const { current } = useCurrentWorkspace()
  const wsId = current?.id
  const canWrite = current ? roleAtLeast(current.role, 'member') : false
  const queryClient = useQueryClient()

  const [page, setPage] = useState(1)
  const [typeFilter, setTypeFilter] = useState('')
  const [accountFilter, setAccountFilter] = useState('')
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [modal, setModal] = useState<{ mode: 'create' } | { mode: 'edit'; txn: PersonalTransaction } | null>(null)
  const [cancelling, setCancelling] = useState<PersonalTransaction | null>(null)
  const [form, setForm] = useState<FormState>(emptyForm)
  const [errs, setErrs] = useState<Record<string, string>>({})
  const [idemKey, setIdemKey] = useState(newIdemKey)

  const filterParams = {
    page, size: PAGE_SIZE,
    type: typeFilter || undefined,
    account_id: accountFilter ? Number(accountFilter) : undefined,
    from: fromDate || undefined,
    to: toDate || undefined,
  }

  const listQuery = useQuery({
    queryKey: ['personal-transactions', wsId, filterParams],
    queryFn: () => listTransactions(filterParams),
    enabled: !!wsId,
  })
  const accountsQuery = useQuery({
    queryKey: ['personal-accounts', wsId],
    queryFn: listAccounts,
    enabled: !!wsId,
  })
  const categoriesQuery = useQuery({
    queryKey: ['personal-categories', wsId],
    queryFn: listCategories,
    enabled: !!wsId,
  })

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['personal-transactions', wsId] })
    queryClient.invalidateQueries({ queryKey: ['personal-accounts', wsId] })
    queryClient.invalidateQueries({ queryKey: ['personal-analytics', wsId] })
    queryClient.invalidateQueries({ queryKey: [String(wsId)] }) // 홈 화면을 포함한 해당 워크스페이스 쿼리 전체 갱신
  }

  const saveMutation = useMutation({
    mutationFn: () => {
      const body = {
        account_id: Number(form.account_id),
        category_id: form.category_id ? Number(form.category_id) : null,
        txn_date: form.txn_date,
        type: form.type,
        amount: form.amount,
        memo: form.memo || null,
      }
      if (modal?.mode === 'edit') return updateTransaction(modal.txn.id, body)
      return createTransaction(body, idemKey)
    },
    onSuccess: () => {
      toast.success(modal?.mode === 'edit' ? '거래가 수정되었습니다' : '거래가 등록되었습니다')
      setModal(null)
      setIdemKey(newIdemKey())
      invalidate()
    },
    onError: (e) => toast.error(toUserMessage(e)),
  })

  const cancelMutation = useMutation({
    mutationFn: (txn: PersonalTransaction) => deleteTransaction(txn.id),
    onSuccess: () => {
      toast.success('거래가 취소되었습니다')
      setCancelling(null)
      invalidate()
    },
    onError: (e) => {
      setCancelling(null)
      toast.error(toUserMessage(e))
    },
  })

  // 수입 선택 시 수입 카테고리만, 지출 선택 시 지출 카테고리만
  const activeCategories = useMemo(() => {
    const cats = (categoriesQuery.data ?? []).filter((c) => c.type === form.type && c.is_active)
    return cats
  }, [categoriesQuery.data, form.type])

  const activeAccounts = useMemo(
    () => (accountsQuery.data ?? []).filter((a) => a.is_active),
    [accountsQuery.data],
  )

  function validate(): boolean {
    const v: Record<string, string> = {}
    if (!form.account_id) v.account_id = '계좌를 선택해주세요'
    if (!form.amount || Number(form.amount) <= 0) v.amount = '금액은 0보다 커야 합니다'
    if (!form.txn_date) v.txn_date = '날짜를 선택해주세요'
    setErrs(v)
    return Object.keys(v).length === 0
  }

  function openCreate() {
    setForm({ ...emptyForm })
    setErrs({})
    setIdemKey(newIdemKey())
    setModal({ mode: 'create' })
  }

  function openEdit(t: PersonalTransaction) {
    setForm({
      type: t.type, account_id: String(t.account_id),
      category_id: t.category_id != null ? String(t.category_id) : '',
      amount: String(t.amount), txn_date: t.txn_date.slice(0, 10), memo: t.memo ?? '',
    })
    setErrs({})
    setModal({ mode: 'edit', txn: t })
  }

  const rows = listQuery.data?.items ?? []

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-800">수입·지출 관리</h1>
          <p className="mt-1 text-sm text-slate-500">개인 가계부 거래를 기록하고 관리합니다</p>
        </div>
        {canWrite && <Button onClick={openCreate}>+ 거래 등록</Button>}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Select value={typeFilter} onChange={(e) => { setPage(1); setTypeFilter(e.target.value) }} className="w-28">
          <option value="">전체 유형</option>
          <option value="income">수입</option>
          <option value="expense">지출</option>
        </Select>
        <Select value={accountFilter} onChange={(e) => { setPage(1); setAccountFilter(e.target.value) }} className="w-36">
          <option value="">전체 계좌</option>
          {(accountsQuery.data ?? []).map((a: PersonalAccount) => (
            <option key={a.id} value={a.id}>{a.name}</option>
          ))}
        </Select>
        <Input type="date" value={fromDate} onChange={(e) => { setPage(1); setFromDate(e.target.value) }} className="w-36" />
        <span className="text-slate-400">~</span>
        <Input type="date" value={toDate} onChange={(e) => { setPage(1); setToDate(e.target.value) }} className="w-36" />
      </div>

      {listQuery.isLoading && <Spinner />}
      {listQuery.isError && <ErrorState error={listQuery.error} onRetry={() => listQuery.refetch()} />}
      {listQuery.data && (
        <>
          <DataTable
            columns={[
              { key: 'txn_date', label: '날짜', render: (r: PersonalTransaction) => formatDate(r.txn_date) },
              { key: 'type', label: '유형', render: (r: PersonalTransaction) => (
                r.type === 'income'
                  ? <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-600">수입</span>
                  : <span className="rounded-full bg-red-50 px-2 py-0.5 text-xs font-medium text-red-600">지출</span>
              )},
              { key: 'account_name', label: '계좌', render: (r: PersonalTransaction) => r.account_name ?? '-' },
              { key: 'category_name', label: '카테고리', render: (r: PersonalTransaction) => r.category_name ?? '-' },
              { key: 'amount', label: '금액', className: 'text-right', render: (r: PersonalTransaction) => (
                r.type === 'income'
                  ? <span className="font-medium text-emerald-600">+{formatKRW(r.amount)}</span>
                  : <span className="font-medium text-red-600">-{formatKRW(r.amount)}</span>
              )},
              { key: 'memo', label: '메모', render: (r: PersonalTransaction) => (
                <span className="text-xs text-slate-500">{r.memo ?? '-'}</span>
              )},
              ...(canWrite ? [{
                key: 'actions', label: '작업', render: (r: PersonalTransaction) => (
                  <div className="flex gap-1">
                    <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => openEdit(r)}>수정</Button>
                    <Button variant="danger" className="px-2 py-1 text-xs" onClick={() => setCancelling(r)}>취소</Button>
                  </div>
                ),
              }] : []),
            ]}
            rows={rows}
            empty="등록된 거래가 없습니다"
          />
          <Pagination page={page} size={PAGE_SIZE} total={listQuery.data.total} onPage={setPage} />
        </>
      )}

      {/* 등록/수정 모달 */}
      <Modal open={modal !== null} title={modal?.mode === 'edit' ? '거래 수정' : '거래 등록'}
        onClose={() => { if (!saveMutation.isPending) setModal(null) }}>
        <div className="space-y-3">
          <Field label="유형 *">
            <div className="flex gap-2">
              {(['income', 'expense'] as const).map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => setForm({ ...form, type: t, category_id: '' })}
                  className={`flex-1 rounded-lg border px-3 py-2 text-sm font-medium transition-colors ${
                    form.type === t
                      ? t === 'income'
                        ? 'border-emerald-500 bg-emerald-50 text-emerald-700'
                        : 'border-red-400 bg-red-50 text-red-700'
                      : 'border-slate-200 text-slate-500 hover:border-slate-300'
                  }`}
                >
                  {t === 'income' ? '수입' : '지출'}
                </button>
              ))}
            </div>
          </Field>
          <Field label="계좌 *" hint={errs.account_id}>
            <Select value={form.account_id} onChange={(e) => setForm({ ...form, account_id: e.target.value })}>
              <option value="">계좌 선택</option>
              {activeAccounts.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
            </Select>
          </Field>
          <Field label="카테고리">
            <Select value={form.category_id} onChange={(e) => setForm({ ...form, category_id: e.target.value })}>
              <option value="">선택 안 함</option>
              {activeCategories.map((c: PersonalCategory) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
          </Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="금액 *" hint={errs.amount}>
              <Input value={form.amount} inputMode="decimal" onChange={(e) => setForm({ ...form, amount: e.target.value })} placeholder="0" />
            </Field>
            <Field label="날짜 *" hint={errs.txn_date}>
              <Input type="date" value={form.txn_date} onChange={(e) => setForm({ ...form, txn_date: e.target.value })} />
            </Field>
          </div>
          <Field label="메모">
            <Input value={form.memo} onChange={(e) => setForm({ ...form, memo: e.target.value })} />
          </Field>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setModal(null)} disabled={saveMutation.isPending}>취소</Button>
            <Button disabled={saveMutation.isPending}
              onClick={() => { if (validate() && !saveMutation.isPending) saveMutation.mutate() }}>
              {saveMutation.isPending ? '저장 중…' : '저장'}
            </Button>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={cancelling !== null}
        title="거래 취소"
        message={`${cancelling ? formatDate(cancelling.txn_date) : ''} ${cancelling?.category_name ?? ''} ${cancelling ? formatKRW(cancelling.amount) : ''} 거래를 취소하시겠습니까? 계좌 잔액이 복구됩니다.`}
        confirmLabel="거래 취소"
        danger
        onConfirm={() => cancelling && !cancelMutation.isPending && cancelMutation.mutate(cancelling)}
        onCancel={() => setCancelling(null)}
      />
    </div>
  )
}
