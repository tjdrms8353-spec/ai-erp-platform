/** 매출 관리 — 목록·견적 등록·상세(확정/취소/출고/수금) 통합 화면 */
import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  addPayment, cancelSale, createSale, getSale, issueSale, listCustomers, listPayments,
  listProducts, listSales, saleHistory, shipSale, updateSale,
  type Customer, type Payment, type Product, type Sale,
} from '@/api/b2b'
import { toUserMessage } from '@/api/errors'
import {
  Button, ConfirmDialog, DataTable, ErrorState, Field, Input, Modal,
  Pagination, Select, Spinner, StatusBadge, toast,
} from '@/components/ui'
import { formatDate, formatDateTime, formatKRW, formatQty } from '@/lib/format'
import { roleAtLeast } from '@/lib/menus'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'

const PAGE_SIZE = 20

const STATUS_LABEL: Record<string, string> = {
  quote: '견적', issued: '확정', partially_paid: '부분 입금', paid: '수금 완료', cancelled: '취소됨',
}

interface ItemRow { product_id: number | null; description: string; qty: string; unit_price: string }

const emptyItem: ItemRow = { product_id: null, description: '', qty: '1', unit_price: '' }

interface FormState {
  customer_id: string; issue_date: string; due_date: string; memo: string; items: ItemRow[]
}

const emptyForm: FormState = { customer_id: '', issue_date: '', due_date: '', memo: '', items: [{ ...emptyItem }] }

/** 금액 미리보기 — 최종 계산은 서버. 표시용으로만 사용 */
function previewAmounts(items: ItemRow[]) {
  const supply = items.reduce((sum, it) => sum + (Number(it.qty) || 0) * (Number(it.unit_price) || 0), 0)
  const tax = Math.round(supply * 0.1)
  return { supply, tax, total: supply + tax }
}

export function newIdemKey() {
  return crypto.randomUUID()
}

export default function SalesPage() {
  const { current } = useCurrentWorkspace()
  const wsId = current?.id
  const canWrite = current ? roleAtLeast(current.role, 'member') : false
  const queryClient = useQueryClient()

  const [page, setPage] = useState(1)
  const [statusFilter, setStatusFilter] = useState('')
  const [customerFilter, setCustomerFilter] = useState('')
  const [detailId, setDetailId] = useState<number | null>(null)
  const [modal, setModal] = useState<{ mode: 'create' } | { mode: 'edit'; sale: Sale } | null>(null)
  const [paymentSale, setPaymentSale] = useState<Sale | null>(null)
  const [confirming, setConfirming] = useState<{ kind: 'issue' | 'cancel' | 'ship'; sale: Sale } | null>(null)
  const [form, setForm] = useState<FormState>(emptyForm)
  const [errs, setErrs] = useState<Record<string, string>>({})
  // 멱등키 — 같은 작업 재시도에는 유지, 새 작업 시작 시에만 새로 생성
  const [shipKey, setShipKey] = useState(newIdemKey)
  const [payKey, setPayKey] = useState(newIdemKey)

  const listQuery = useQuery({
    queryKey: ['sales', wsId, page, statusFilter, customerFilter],
    queryFn: () => listSales({
      page, size: PAGE_SIZE,
      status: statusFilter || undefined,
      customer_id: customerFilter ? Number(customerFilter) : undefined,
    }),
    enabled: !!wsId,
  })

  const customersQuery = useQuery({
    queryKey: ['customers', wsId, 'for-sale'],
    queryFn: () => listCustomers({ size: 200, is_active: true, relation: 'customer' } as never),
    enabled: !!wsId,
  })

  const productsQuery = useQuery({
    queryKey: ['products', wsId, 'all'],
    queryFn: () => listProducts({ size: 200 }),
    enabled: !!wsId,
  })

  const detailQuery = useQuery({
    queryKey: ['sales', wsId, 'detail', detailId],
    queryFn: () => getSale(detailId!),
    enabled: !!wsId && detailId !== null,
  })

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['sales', wsId] })
    queryClient.invalidateQueries({ queryKey: ['receivables', wsId] })
    queryClient.invalidateQueries({ queryKey: ['inventory', wsId] })
    queryClient.invalidateQueries({ queryKey: [String(wsId)] }) // 홈 포함 워크스페이스 쿼리 전체 갱신 — 홈 키는 [String(wsId), ...] 형식
  }

  const saveMutation = useMutation({
    mutationFn: async () => {
      const payload = {
        customer_id: Number(form.customer_id),
        issue_date: form.issue_date || null,
        due_date: form.due_date || null,
        memo: form.memo || null,
        items: form.items.map((it) => ({
          product_id: it.product_id,
          description: it.description || null,
          qty: it.qty,
          unit_price: it.unit_price,
        })),
      }
      if (modal?.mode === 'edit') return updateSale(modal.sale.id, payload)
      return createSale(payload)
    },
    onSuccess: () => {
      toast.success(modal?.mode === 'edit' ? '견적이 수정되었습니다' : '견적이 저장되었습니다')
      setModal(null)
      invalidate()
    },
    onError: (e) => toast.error(toUserMessage(e)),
  })

  const actionMutation = useMutation({
    mutationFn: async ({ kind, sale }: { kind: 'issue' | 'cancel' | 'ship'; sale: Sale }) => {
      if (kind === 'issue') return issueSale(sale.id)
      if (kind === 'cancel') return cancelSale(sale.id)
      return shipSale(sale.id, shipKey)
    },
    onSuccess: (_d, { kind }) => {
      toast.success(kind === 'issue' ? '매출이 확정되었습니다' : kind === 'cancel' ? '매출이 취소되었습니다' : '출고 처리되었습니다')
      setConfirming(null)
      setShipKey(newIdemKey()) // 성공한 작업은 종료 — 다음 작업은 새 키
      invalidate()
    },
    onError: (e) => {
      // 실패 시 멱등키 유지 — 재시도하면 같은 키로 중복 방지
      setConfirming(null)
      toast.error(toUserMessage(e))
    },
  })

  function validateForm(): boolean {
    const v: Record<string, string> = {}
    if (!form.customer_id) v.customer_id = '고객사를 선택해주세요'
    if (form.items.length === 0) v.items = '상품을 1개 이상 추가해주세요'
    for (const it of form.items) {
      if (!it.product_id) { v.items = '모든 품목의 상품을 선택해주세요'; break }
      if (!it.qty || Number(it.qty) <= 0) { v.items = '수량은 0보다 커야 합니다'; break }
      if (!it.unit_price || Number(it.unit_price) < 0) { v.items = '단가를 입력해주세요'; break }
    }
    setErrs(v)
    return Object.keys(v).length === 0
  }

  function openCreate() {
    setForm({ ...emptyForm, issue_date: new Date().toISOString().slice(0, 10), items: [{ ...emptyItem }] })
    setErrs({})
    setModal({ mode: 'create' })
  }

  function openEdit(sale: Sale) {
    setForm({
      customer_id: String(sale.customer_id),
      issue_date: sale.issue_date ?? '', due_date: sale.due_date ?? '', memo: sale.memo ?? '',
      items: sale.items.map((it) => ({
        product_id: it.product_id, description: it.description ?? '',
        qty: String(it.qty), unit_price: String(it.unit_price),
      })),
    })
    setErrs({})
    setModal({ mode: 'edit', sale })
  }

  const rows = useMemo(() => listQuery.data?.items ?? [], [listQuery.data])
  const products = productsQuery.data?.items ?? []
  const customers = customersQuery.data?.items ?? []
  const preview = previewAmounts(form.items)

  function setItem(idx: number, patch: Partial<ItemRow>) {
    const items = form.items.map((it, i) => {
      if (i !== idx) return it
      const next = { ...it, ...patch }
      // 상품 선택 시 기본 단가·설명 보완
      if (patch.product_id) {
        const p = products.find((pr) => pr.id === patch.product_id)
        if (p) {
          if (!next.unit_price) next.unit_price = String(p.price)
          if (!next.description) next.description = p.name
        }
      }
      return next
    })
    setForm({ ...form, items })
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-800">매출 관리</h1>
          <p className="mt-1 text-sm text-slate-500">견적 작성부터 매출 확정, 출고, 수금까지 관리합니다</p>
        </div>
        {canWrite && <Button onClick={openCreate}>+ 견적 작성</Button>}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Select value={statusFilter} onChange={(e) => { setPage(1); setStatusFilter(e.target.value) }}>
          <option value="">전체 상태</option>
          {Object.entries(STATUS_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </Select>
        <Select value={customerFilter} onChange={(e) => { setPage(1); setCustomerFilter(e.target.value) }}>
          <option value="">전체 거래처</option>
          {customers.map((c) => <option key={c.id} value={c.id}>{c.name}</option>)}
        </Select>
      </div>

      {listQuery.isLoading && <Spinner />}
      {listQuery.isError && <ErrorState error={listQuery.error} onRetry={() => listQuery.refetch()} />}
      {listQuery.data && (
        <>
          <DataTable
            columns={[
              { key: 'doc_no', label: '문서 번호', render: (r: Sale) => (
                <span className="font-mono text-xs font-medium text-slate-800">{r.doc_no}</span>
              )},
              { key: 'customer_name', label: '거래처', render: (r: Sale) => r.customer_name ?? '-' },
              { key: 'issue_date', label: '매출일', render: (r: Sale) => formatDate(r.issue_date) },
              { key: 'supply_amount', label: '공급가액', className: 'text-right', render: (r: Sale) => formatKRW(r.supply_amount) },
              { key: 'tax_amount', label: '부가세', className: 'text-right', render: (r: Sale) => formatKRW(r.tax_amount) },
              { key: 'total_amount', label: '총액', className: 'text-right', render: (r: Sale) => (
                <span className="font-medium">{formatKRW(r.total_amount)}</span>
              )},
              { key: 'receivable_amount', label: '미수금', className: 'text-right', render: (r: Sale) => (
                Number(r.receivable_amount) > 0
                  ? <span className="text-amber-600">{formatKRW(r.receivable_amount)}</span>
                  : <span className="text-slate-400">-</span>
              )},
              { key: 'status', label: '상태', render: (r: Sale) => <StatusBadge status={r.status} /> },
              { key: 'shipped', label: '출고', render: (r: Sale) => (
                r.shipped_at
                  ? <span className="text-xs text-emerald-600">출고됨</span>
                  : <span className="text-xs text-slate-400">미출고</span>
              )},
            ]}
            rows={rows}
            empty="등록된 매출이 없습니다"
            onRowClick={(r) => setDetailId(r.id)}
          />
          <Pagination page={page} size={PAGE_SIZE} total={listQuery.data.total} onPage={setPage} />
        </>
      )}

      {/* 등록/수정 모달 */}
      <Modal
        open={modal !== null}
        title={modal?.mode === 'edit' ? '견적 수정' : '견적 작성'}
        onClose={() => { if (!saveMutation.isPending) setModal(null) }}
      >
        <div className="space-y-3">
          <Field label="고객사 *" hint={errs.customer_id}>
            <Select value={form.customer_id} onChange={(e) => setForm({ ...form, customer_id: e.target.value })}>
              <option value="">고객사 선택</option>
              {customers.map((c: Customer) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
          </Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="매출일">
              <Input type="date" value={form.issue_date} onChange={(e) => setForm({ ...form, issue_date: e.target.value })} />
            </Field>
            <Field label="지급 기한">
              <Input type="date" value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} />
            </Field>
          </div>

          {/* 품목 입력 */}
          <div>
            <div className="mb-1 flex items-center justify-between">
              <span className="text-sm font-medium text-slate-700">품목 *</span>
              <Button variant="secondary" className="px-2 py-1 text-xs"
                onClick={() => setForm({ ...form, items: [...form.items, { ...emptyItem }] })}>
                + 품목 추가
              </Button>
            </div>
            {errs.items && <p className="mb-1 text-xs text-red-600">{errs.items}</p>}
            <div className="space-y-2">
              {form.items.map((it, idx) => (
                <div key={idx} className="flex items-center gap-1">
                  <Select className="flex-1" value={it.product_id ?? ''}
                    onChange={(e) => setItem(idx, { product_id: e.target.value ? Number(e.target.value) : null })}>
                    <option value="">상품 선택</option>
                    {products.map((p: Product) => (
                      <option key={p.id} value={p.id}>{p.name} ({p.sku})</option>
                    ))}
                  </Select>
                  <Input className="w-16" placeholder="수량" inputMode="decimal" value={it.qty}
                    onChange={(e) => setItem(idx, { qty: e.target.value })} />
                  <Input className="w-24" placeholder="단가" inputMode="decimal" value={it.unit_price}
                    onChange={(e) => setItem(idx, { unit_price: e.target.value })} />
                  <button type="button" className="px-1 text-slate-400 hover:text-red-500"
                    onClick={() => setForm({ ...form, items: form.items.filter((_, i) => i !== idx) })}
                    disabled={form.items.length <= 1}>✕</button>
                </div>
              ))}
            </div>
          </div>

          {/* 금액 미리보기 — 최종 계산은 서버 */}
          <div className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600">
            공급가액 {formatKRW(preview.supply)} + 부가세 {formatKRW(preview.tax)}
            = <strong className="text-slate-800">{formatKRW(preview.total)}</strong>
            <span className="ml-1 text-xs text-slate-400">(미리보기, 최종 금액은 서버 계산)</span>
          </div>

          <Field label="메모">
            <Input value={form.memo} onChange={(e) => setForm({ ...form, memo: e.target.value })} />
          </Field>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setModal(null)} disabled={saveMutation.isPending}>취소</Button>
            <Button disabled={saveMutation.isPending}
              onClick={() => { if (validateForm() && !saveMutation.isPending) saveMutation.mutate() }}>
              {saveMutation.isPending ? '저장 중…' : '저장'}
            </Button>
          </div>
        </div>
      </Modal>

      {/* 상세 모달 */}
      {detailId !== null && (
        <SaleDetailModal
          saleId={detailId}
          wsId={wsId!}
          canWrite={canWrite}
          sale={detailQuery.data}
          isLoading={detailQuery.isLoading}
          onClose={() => setDetailId(null)}
          onEdit={(s) => { setDetailId(null); openEdit(s) }}
          onAction={(kind, sale) => {
            if (kind === 'ship') setShipKey(newIdemKey()) // 새 출고 작업 — 새 멱등키
            setConfirming({ kind, sale })
          }}
          onPayment={(s) => { setPayKey(newIdemKey()); setPaymentSale(s) }}
        />
      )}

      {/* 작업 확인창 */}
      <ConfirmDialog
        open={confirming !== null}
        title={confirming?.kind === 'issue' ? '매출 확정' : confirming?.kind === 'cancel' ? '매출 취소' : '출고 처리'}
        message={
          confirming?.kind === 'issue'
            ? `${confirming.sale.doc_no} 견적을 매출로 확정하시겠습니까? 확정 후에는 품목을 수정할 수 없습니다.`
            : confirming?.kind === 'cancel'
              ? `${confirming?.sale.doc_no} 매출을 취소하시겠습니까? 수금·출고 이력이 있으면 취소되지 않습니다.`
              : `${confirming?.sale.doc_no} 매출을 출고 처리하시겠습니까? 재고 관리 상품의 재고가 차감됩니다.`
        }
        confirmLabel={confirming?.kind === 'issue' ? '확정' : confirming?.kind === 'cancel' ? '매출 취소' : '출고'}
        danger={confirming?.kind === 'cancel'}
        onConfirm={() => confirming && !actionMutation.isPending && actionMutation.mutate(confirming)}
        onCancel={() => setConfirming(null)}
      />

      {/* 수금 모달 */}
      {paymentSale && (
        <PaymentModal
          sale={paymentSale}
          idemKey={payKey}
          onClose={() => setPaymentSale(null)}
          onDone={() => { setPaymentSale(null); invalidate() }}
        />
      )}
    </div>
  )
}

/* ── 매출 상세 모달 ─────────────────────────────────── */

function SaleDetailModal({ saleId, wsId, canWrite, sale, isLoading, onClose, onEdit, onAction, onPayment }: {
  saleId: number
  wsId: number
  canWrite: boolean
  sale: Sale | undefined
  isLoading: boolean
  onClose: () => void
  onEdit: (s: Sale) => void
  onAction: (kind: 'issue' | 'cancel' | 'ship', sale: Sale) => void
  onPayment: (s: Sale) => void
}) {
  const paymentsQuery = useQuery({
    queryKey: ['sales', wsId, 'payments', saleId],
    queryFn: () => listPayments(saleId),
    enabled: !!sale,
  })
  const historyQuery = useQuery({
    queryKey: ['sales', wsId, 'history', saleId],
    queryFn: () => saleHistory(saleId),
    enabled: !!sale,
  })

  return (
    <Modal open title={`매출 상세 — ${sale?.doc_no ?? ''}`} onClose={onClose}>
      {isLoading && <Spinner />}
      {sale && (
        <div className="space-y-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={sale.status} />
            <span className="text-slate-500">{sale.customer_name}</span>
            <span className="text-slate-400">{formatDate(sale.issue_date)}</span>
            {sale.shipped_at
              ? <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs text-emerald-700">출고됨 {formatDateTime(sale.shipped_at)}</span>
              : <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-500">미출고</span>}
          </div>

          <table className="w-full text-xs">
            <thead>
              <tr className="border-b text-left text-slate-500">
                <th className="py-1">품목</th><th className="py-1 text-right">수량</th>
                <th className="py-1 text-right">단가</th><th className="py-1 text-right">금액</th>
              </tr>
            </thead>
            <tbody>
              {sale.items.map((it) => (
                <tr key={it.id} className="border-b border-slate-100">
                  <td className="py-1.5">{it.description}</td>
                  <td className="py-1.5 text-right">{formatQty(it.qty)}</td>
                  <td className="py-1.5 text-right">{formatKRW(it.unit_price)}</td>
                  <td className="py-1.5 text-right">{formatKRW(it.amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <div className="space-y-0.5 text-right text-sm">
            <div>공급가액 {formatKRW(sale.supply_amount)} + 부가세 {formatKRW(sale.tax_amount)}</div>
            <div className="font-bold">총액 {formatKRW(sale.total_amount)}</div>
            <div className="text-slate-600">
              수금 {formatKRW(sale.paid_amount)} / 미수금{' '}
              <span className={Number(sale.receivable_amount) > 0 ? 'font-medium text-amber-600' : ''}>
                {formatKRW(sale.receivable_amount)}
              </span>
            </div>
          </div>

          {/* 수금 내역 */}
          <div>
            <h4 className="mb-1 text-xs font-semibold text-slate-600">수금 내역</h4>
            {(paymentsQuery.data ?? []).length === 0
              ? <p className="text-xs text-slate-400">수금 내역이 없습니다</p>
              : (paymentsQuery.data ?? []).map((p: Payment) => (
                <div key={p.id} className="flex justify-between text-xs text-slate-600">
                  <span>{formatDate(p.paid_date)} {p.method ?? ''} {p.memo ?? ''}</span>
                  <span>{formatKRW(p.amount)}</span>
                </div>
              ))}
          </div>

          {/* 처리 이력 */}
          <div>
            <h4 className="mb-1 text-xs font-semibold text-slate-600">처리 이력</h4>
            {(historyQuery.data ?? []).map((h, i) => (
              <div key={i} className="text-xs text-slate-500">{formatDateTime(h.created_at)} — {h.action}</div>
            ))}
          </div>

          {/* 상태별 작업 버튼 */}
          {canWrite && (
            <div className="flex flex-wrap justify-end gap-2 border-t pt-3">
              {sale.status === 'quote' && (
                <>
                  <Button variant="secondary" onClick={() => onEdit(sale)}>견적 수정</Button>
                  <Button onClick={() => onAction('issue', sale)}>매출 확정</Button>
                </>
              )}
              {['issued', 'partially_paid'].includes(sale.status) && Number(sale.receivable_amount) > 0 && (
                <Button onClick={() => onPayment(sale)}>수금 등록</Button>
              )}
              {['issued', 'partially_paid', 'paid'].includes(sale.status) && !sale.shipped_at && (
                <Button variant="secondary" onClick={() => onAction('ship', sale)}>출고 처리</Button>
              )}
              {['quote', 'issued'].includes(sale.status) && (
                <Button variant="danger" onClick={() => onAction('cancel', sale)}>매출 취소</Button>
              )}
            </div>
          )}
        </div>
      )}
    </Modal>
  )
}

/* ── 수금 등록 모달 ─────────────────────────────────── */

function PaymentModal({ sale, idemKey, onClose, onDone }: {
  sale: Sale
  idemKey: string
  onClose: () => void
  onDone: () => void
}) {
  const [paidDate, setPaidDate] = useState(() => new Date().toISOString().slice(0, 10))
  const [amount, setAmount] = useState('')
  const [method, setMethod] = useState('bank')
  const [memo, setMemo] = useState('')
  const [err, setErr] = useState('')

  const receivable = Number(sale.receivable_amount)

  const mutation = useMutation({
    mutationFn: () => addPayment(sale.id, {
      paid_date: paidDate, amount, method: method || null, memo: memo || null,
    }, idemKey),
    onSuccess: () => {
      toast.success('수금이 등록되었습니다')
      onDone()
    },
    onError: (e) => toast.error(toUserMessage(e)),
  })

  function submit() {
    const n = Number(amount)
    if (!amount || n <= 0) { setErr('수금액은 0보다 커야 합니다'); return }
    if (n > receivable) { setErr(`잔여 미수금(${formatKRW(sale.receivable_amount)})을 초과할 수 없습니다`); return }
    setErr('')
    if (!mutation.isPending) mutation.mutate()
  }

  return (
    <Modal open title={`수금 등록 — ${sale.doc_no}`} onClose={() => { if (!mutation.isPending) onClose() }}>
      <div className="space-y-3">
        <div className="rounded-lg bg-slate-50 px-3 py-2 text-sm">
          총액 {formatKRW(sale.total_amount)} / 누적 수금 {formatKRW(sale.paid_amount)} /{' '}
          <strong className="text-amber-600">잔여 미수금 {formatKRW(sale.receivable_amount)}</strong>
        </div>
        <Field label="입금 날짜 *">
          <Input type="date" value={paidDate} onChange={(e) => setPaidDate(e.target.value)} />
        </Field>
        <Field label="수금액 *" hint={err}>
          <div className="flex gap-2">
            <Input value={amount} inputMode="decimal" onChange={(e) => setAmount(e.target.value)} placeholder="0" />
            <Button variant="secondary" type="button" onClick={() => setAmount(String(receivable))}>전액</Button>
          </div>
        </Field>
        <Field label="결제수단">
          <Select value={method} onChange={(e) => setMethod(e.target.value)}>
            <option value="bank">계좌이체</option>
            <option value="card">카드</option>
            <option value="cash">현금</option>
          </Select>
        </Field>
        <Field label="메모">
          <Input value={memo} onChange={(e) => setMemo(e.target.value)} />
        </Field>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>취소</Button>
          <Button onClick={submit} disabled={mutation.isPending}>
            {mutation.isPending ? '등록 중…' : '수금 등록'}
          </Button>
        </div>
      </div>
    </Modal>
  )
}
