/** 경비 관리 — 목록·기간/분류/검색 필터·합계(전체 범위)·등록·수정·삭제 */
import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  createExpense, deleteExpense, expenseSummary, listCustomers, listExpenseCategories, listExpenses,
  updateExpense, type Expense, type ExpensePayload,
} from '@/api/b2b'
import { toUserMessage } from '@/api/errors'
import {
  Button, ConfirmDialog, DataTable, ErrorState, Field, Input, Modal,
  Pagination, Select, Spinner, toast,
} from '@/components/ui'
import { formatDate, formatKRW } from '@/lib/format'
import { roleAtLeast } from '@/lib/menus'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'

const PAGE_SIZE = 20

const PAYMENT_METHODS = [
  { value: '', label: '선택 안 함' },
  { value: 'card', label: '카드' },
  { value: 'cash', label: '현금' },
  { value: 'transfer', label: '계좌이체' },
]

const PAYMENT_LABEL: Record<string, string> = { card: '카드', cash: '현금', transfer: '계좌이체' }

interface FormState {
  category_id: string; expense_date: string; amount: string
  payee: string; payment_method: string; memo: string
  customer_id: string
}

const emptyForm: FormState = {
  category_id: '', expense_date: '', amount: '', payee: '', payment_method: '', memo: '', customer_id: '',
}

function toForm(e: Expense): FormState {
  return {
    category_id: String(e.category_id), expense_date: e.expense_date.slice(0, 10),
    amount: String(e.amount), payee: e.payee ?? '', payment_method: e.payment_method ?? '',
    memo: e.memo ?? '', customer_id: e.customer_id != null ? String(e.customer_id) : '',
  }
}

function validate(f: FormState): Record<string, string> {
  const errs: Record<string, string> = {}
  if (!f.category_id) errs.category_id = '경비 분류를 선택해주세요'
  if (!f.expense_date) {
    errs.expense_date = '사용 날짜를 선택해주세요'
  } else if (Number.isNaN(new Date(f.expense_date).getTime())) {
    errs.expense_date = '올바른 날짜를 입력해주세요'
  }
  if (!f.amount) {
    errs.amount = '금액을 입력해주세요'
  } else if (!/^\d+(\.\d{1,2})?$/.test(f.amount) || Number(f.amount) <= 0) {
    errs.amount = '금액은 0보다 큰 값이어야 합니다 (소수점 둘째 자리까지)'
  }
  return errs
}

export default function ExpensesPage() {
  const { current } = useCurrentWorkspace()
  const wsId = current?.id
  const canWrite = current ? roleAtLeast(current.role, 'member') : false
  const queryClient = useQueryClient()

  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const [search, setSearch] = useState('')
  const [fromDate, setFromDate] = useState('')
  const [toDate, setToDate] = useState('')
  const [categoryFilter, setCategoryFilter] = useState('')
  const [modal, setModal] = useState<{ mode: 'create' } | { mode: 'edit'; expense: Expense } | null>(null)
  const [deleting, setDeleting] = useState<Expense | null>(null)
  const [form, setForm] = useState<FormState>(emptyForm)
  const [errs, setErrs] = useState<Record<string, string>>({})

  const filter = useMemo(() => ({
    from: fromDate || undefined,
    to: toDate || undefined,
    category_id: categoryFilter ? Number(categoryFilter) : undefined,
    q: search || undefined,
  }), [fromDate, toDate, categoryFilter, search])

  const catQuery = useQuery({
    queryKey: ['expense-categories', wsId],
    queryFn: listExpenseCategories,
    enabled: !!wsId,
  })

  const listQuery = useQuery({
    queryKey: ['expenses', wsId, page, filter],
    queryFn: () => listExpenses({ page, size: PAGE_SIZE, ...filter }),
    enabled: !!wsId,
  })

  // 합계는 현재 페이지가 아닌 필터 범위 전체 기준
  const summaryQuery = useQuery({
    queryKey: ['expense-summary', wsId, filter],
    queryFn: () => expenseSummary(filter),
    enabled: !!wsId,
  })

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['expenses', wsId] })
    queryClient.invalidateQueries({ queryKey: ['expense-summary', wsId] })
  }

  const customersQuery = useQuery({
    queryKey: ['customers', wsId, 'for-expense'],
    queryFn: () => listCustomers({ size: 200, is_active: true }),
    enabled: !!wsId,
  })

  const saveMutation = useMutation({
    mutationFn: async () => {
      const payload: ExpensePayload = {
        category_id: Number(form.category_id),
        expense_date: form.expense_date,
        amount: form.amount,
        payee: form.payee || null,
        payment_method: form.payment_method || null,
        memo: form.memo || null,
        customer_id: form.customer_id ? Number(form.customer_id) : null,
      }
      if (modal?.mode === 'edit') return updateExpense(modal.expense.id, payload)
      return createExpense(payload)
    },
    onSuccess: () => {
      toast.success(modal?.mode === 'edit' ? '경비가 수정되었습니다' : '경비가 등록되었습니다')
      setModal(null)
      invalidate()
    },
    onError: (e) => toast.error(toUserMessage(e)),
  })

  const deleteMutation = useMutation({
    mutationFn: (id: number) => deleteExpense(id),
    onSuccess: () => {
      toast.success('경비가 삭제되었습니다')
      setDeleting(null)
      invalidate()
    },
    onError: (e) => {
      setDeleting(null)
      toast.error(toUserMessage(e))
    },
  })

  function openCreate() {
    setForm({ ...emptyForm, expense_date: new Date().toISOString().slice(0, 10) })
    setErrs({})
    setModal({ mode: 'create' })
  }

  function openEdit(e: Expense) {
    setForm(toForm(e))
    setErrs({})
    setModal({ mode: 'edit', expense: e })
  }

  function submit() {
    const v = validate(form)
    setErrs(v)
    if (Object.keys(v).length > 0 || saveMutation.isPending) return
    saveMutation.mutate()
  }

  const rows = useMemo(() => listQuery.data?.items ?? [], [listQuery.data])
  const modalInitial = modal?.mode === 'edit' ? toForm(modal.expense) : emptyForm

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-800">경비 관리</h1>
          <p className="mt-1 text-sm text-slate-500">사업 경비 지출 내역을 기록하고 조회합니다</p>
        </div>
        {canWrite && <Button onClick={openCreate}>+ 경비 등록</Button>}
      </div>

      {/* 검색·필터 */}
      <div className="flex flex-wrap items-center gap-2">
        <form
          className="flex gap-2"
          onSubmit={(e) => { e.preventDefault(); setPage(1); setSearch(q) }}
        >
          <Input
            placeholder="지출처·메모 검색"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            className="w-48"
          />
          <Button type="submit" variant="secondary">검색</Button>
        </form>
        <Input
          type="date"
          value={fromDate}
          onChange={(e) => { setPage(1); setFromDate(e.target.value) }}
          className="w-38"
          aria-label="시작일"
        />
        <span className="text-slate-400">~</span>
        <Input
          type="date"
          value={toDate}
          onChange={(e) => { setPage(1); setToDate(e.target.value) }}
          className="w-38"
          aria-label="종료일"
        />
        <Select value={categoryFilter} onChange={(e) => { setPage(1); setCategoryFilter(e.target.value) }}>
          <option value="">전체 분류</option>
          {(catQuery.data ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>
      </div>

      {/* 합계 — 필터 범위 전체 기준 */}
      <div className="rounded-lg border border-slate-200 bg-slate-50 px-4 py-3 text-sm">
        {summaryQuery.isLoading && <span className="text-slate-400">합계 계산 중…</span>}
        {summaryQuery.isError && <span className="text-slate-400">합계를 불러오지 못했습니다</span>}
        {summaryQuery.data && (
          <span className="text-slate-700">
            조회 범위 합계: <strong className="text-slate-900">{formatKRW(summaryQuery.data.total_amount)}</strong>
            <span className="ml-2 text-slate-500">({summaryQuery.data.count}건)</span>
            {(filter.from || filter.to || filter.q || filter.category_id) && (
              <span className="ml-2 text-xs text-slate-400">— 현재 필터 조건 전체 범위 기준</span>
            )}
          </span>
        )}
      </div>

      {listQuery.isLoading && <Spinner />}
      {listQuery.isError && <ErrorState error={listQuery.error} onRetry={() => listQuery.refetch()} />}
      {listQuery.data && (
        <>
          <DataTable
            columns={[
              { key: 'expense_date', label: '사용 날짜', render: (r: Expense) => formatDate(r.expense_date) },
              { key: 'category_name', label: '분류', render: (r: Expense) => r.category_name ?? '-' },
              { key: 'customer', label: '거래처', render: (r: Expense) => r.customer_name ?? '-' },
              { key: 'payee', label: '지출처', render: (r: Expense) => (
                <span className="font-medium text-slate-800">{r.payee ?? '-'}</span>
              )},
              { key: 'amount', label: '금액', className: 'text-right', render: (r: Expense) => formatKRW(r.amount) },
              { key: 'payment_method', label: '결제수단', render: (r: Expense) => (
                r.payment_method ? (PAYMENT_LABEL[r.payment_method] ?? r.payment_method) : '-'
              )},
              { key: 'memo', label: '메모', render: (r: Expense) => (
                <span className="block max-w-48 truncate text-slate-500">{r.memo ?? '-'}</span>
              )},
              ...(canWrite ? [{
                key: 'actions', label: '작업', render: (r: Expense) => (
                  <div className="flex gap-1" onClick={(e) => e.stopPropagation()}>
                    <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => openEdit(r)}>수정</Button>
                    <Button variant="danger" className="px-2 py-1 text-xs" onClick={() => setDeleting(r)}>삭제</Button>
                  </div>
                ),
              }] : []),
            ]}
            rows={rows}
            empty="등록된 경비가 없습니다"
            onRowClick={canWrite ? openEdit : undefined}
          />
          <Pagination page={page} size={PAGE_SIZE} total={listQuery.data.total} onPage={setPage} />
        </>
      )}

      <Modal
        open={modal !== null}
        title={modal?.mode === 'edit' ? '경비 수정' : '경비 등록'}
        onClose={() => {
          if (saveMutation.isPending) return
          if (JSON.stringify(form) !== JSON.stringify(modalInitial)) {
            if (!window.confirm('변경 내용이 저장되지 않습니다. 닫으시겠습니까?')) return
          }
          setModal(null)
        }}
      >
        <div className="space-y-3">
          <Field label="경비 분류 *" hint={errs.category_id}>
            <Select value={form.category_id} onChange={(e) => setForm({ ...form, category_id: e.target.value })}>
              <option value="">분류 선택</option>
              {(catQuery.data ?? []).map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
          </Field>
          <Field label="사용 날짜 *" hint={errs.expense_date}>
            <Input
              type="date"
              value={form.expense_date}
              onChange={(e) => setForm({ ...form, expense_date: e.target.value })}
            />
          </Field>
          <Field label="금액 *" hint={errs.amount}>
            <Input
              value={form.amount}
              inputMode="decimal"
              onChange={(e) => setForm({ ...form, amount: e.target.value })}
              placeholder="0"
            />
          </Field>
          <Field label="지출처">
            <Input value={form.payee} onChange={(e) => setForm({ ...form, payee: e.target.value })} />
          </Field>
          <Field label="거래처 (선택)">
            <Select value={form.customer_id} onChange={(e) => setForm({ ...form, customer_id: e.target.value })}>
              <option value="">선택 안 함</option>
              {(customersQuery.data?.items ?? []).map((c) => (
                <option key={c.id} value={c.id}>{c.name}</option>
              ))}
            </Select>
          </Field>
          <Field label="결제수단">
            <Select value={form.payment_method} onChange={(e) => setForm({ ...form, payment_method: e.target.value })}>
              {PAYMENT_METHODS.map((m) => <option key={m.value} value={m.value}>{m.label}</option>)}
            </Select>
          </Field>
          <Field label="메모">
            <Input value={form.memo} onChange={(e) => setForm({ ...form, memo: e.target.value })} />
          </Field>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setModal(null)} disabled={saveMutation.isPending}>취소</Button>
            <Button onClick={submit} disabled={saveMutation.isPending}>
              {saveMutation.isPending ? '저장 중…' : '저장'}
            </Button>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={deleting !== null}
        title="경비 삭제"
        message={`${formatDate(deleting?.expense_date)} ${deleting?.payee ?? ''} ${formatKRW(deleting?.amount)} 경비를 삭제하시겠습니까?`}
        confirmLabel="삭제"
        danger
        onConfirm={() => deleting && deleteMutation.mutate(deleting.id)}
        onCancel={() => setDeleting(null)}
      />
    </div>
  )
}
