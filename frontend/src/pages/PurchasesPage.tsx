/** 매입·발주 관리 — 목록·발주 등록·상세(확정/취소)·부분 입고 통합 화면 */
import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  cancelPurchase, confirmPurchase, createPurchase, getPurchase, listCustomers, listProducts,
  listPurchasesFull, listReceipts, receivePurchase, updatePurchase,
  type Customer, type Product, type PurchaseFull, type PurchaseItem,
} from '@/api/b2b'
import { toUserMessage } from '@/api/errors'
import {
  Button, ConfirmDialog, DataTable, ErrorState, Field, Input, Modal,
  Pagination, Select, Spinner, StatusBadge, toast,
} from '@/components/ui'
import { formatDate, formatKRW, formatQty } from '@/lib/format'
import { roleAtLeast } from '@/lib/menus'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'
import { newIdemKey } from '@/pages/SalesPage'

const PAGE_SIZE = 20

const STATUS_LABEL: Record<string, string> = {
  draft: '작성 중', ordered: '발주 확정', partially_received: '부분 입고', received: '입고 완료', cancelled: '취소됨',
}

interface ItemRow { product_id: number | null; description: string; qty: string; unit_price: string }
const emptyItem: ItemRow = { product_id: null, description: '', qty: '1', unit_price: '' }

interface FormState {
  customer_id: string; order_date: string; expected_date: string; memo: string; items: ItemRow[]
}
const emptyForm: FormState = { customer_id: '', order_date: '', expected_date: '', memo: '', items: [{ ...emptyItem }] }

function previewAmounts(items: ItemRow[]) {
  const supply = items.reduce((sum, it) => sum + (Number(it.qty) || 0) * (Number(it.unit_price) || 0), 0)
  const tax = Math.round(supply * 0.1)
  return { supply, tax, total: supply + tax }
}

export default function PurchasesPage() {
  const { current } = useCurrentWorkspace()
  const wsId = current?.id
  const canWrite = current ? roleAtLeast(current.role, 'member') : false
  const queryClient = useQueryClient()

  const [page, setPage] = useState(1)
  const [statusFilter, setStatusFilter] = useState('')
  const [detailId, setDetailId] = useState<number | null>(null)
  const [modal, setModal] = useState<{ mode: 'create' } | { mode: 'edit'; purchase: PurchaseFull } | null>(null)
  const [receiving, setReceiving] = useState<PurchaseFull | null>(null)
  const [confirming, setConfirming] = useState<{ kind: 'confirm' | 'cancel'; purchase: PurchaseFull } | null>(null)
  const [form, setForm] = useState<FormState>(emptyForm)
  const [errs, setErrs] = useState<Record<string, string>>({})
  const [receiptKey, setReceiptKey] = useState(newIdemKey)

  const listQuery = useQuery({
    queryKey: ['purchases', wsId, page, statusFilter],
    queryFn: () => listPurchasesFull({ page, size: PAGE_SIZE, status: statusFilter || undefined }),
    enabled: !!wsId,
  })

  const suppliersQuery = useQuery({
    queryKey: ['customers', wsId, 'for-purchase'],
    queryFn: () => listCustomers({ size: 200, is_active: true, relation: 'supplier' } as never),
    enabled: !!wsId,
  })

  const productsQuery = useQuery({
    queryKey: ['products', wsId, 'all'],
    queryFn: () => listProducts({ size: 200 }),
    enabled: !!wsId,
  })

  const detailQuery = useQuery({
    queryKey: ['purchases', wsId, 'detail', detailId],
    queryFn: () => getPurchase(detailId!),
    enabled: !!wsId && detailId !== null,
  })

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['purchases', wsId] })
    queryClient.invalidateQueries({ queryKey: ['inventory', wsId] })
    queryClient.invalidateQueries({ queryKey: [String(wsId)] }) // 홈 포함 워크스페이스 쿼리 전체 갱신 — 홈 키는 [String(wsId), ...] 형식
  }

  const saveMutation = useMutation({
    mutationFn: async () => {
      const payload = {
        customer_id: Number(form.customer_id),
        order_date: form.order_date || null,
        expected_date: form.expected_date || null,
        memo: form.memo || null,
        items: form.items.map((it) => ({
          product_id: it.product_id, description: it.description || null,
          qty: it.qty, unit_price: it.unit_price,
        })),
      }
      if (modal?.mode === 'edit') return updatePurchase(modal.purchase.id, payload)
      return createPurchase(payload)
    },
    onSuccess: () => {
      toast.success(modal?.mode === 'edit' ? '발주서가 수정되었습니다' : '발주서가 저장되었습니다')
      setModal(null)
      invalidate()
    },
    onError: (e) => toast.error(toUserMessage(e)),
  })

  const actionMutation = useMutation({
    mutationFn: ({ kind, purchase }: { kind: 'confirm' | 'cancel'; purchase: PurchaseFull }) =>
      kind === 'confirm' ? confirmPurchase(purchase.id) : cancelPurchase(purchase.id),
    onSuccess: (_d, { kind }) => {
      toast.success(kind === 'confirm' ? '발주가 확정되었습니다' : '발주가 취소되었습니다')
      setConfirming(null)
      invalidate()
    },
    onError: (e) => {
      setConfirming(null)
      toast.error(toUserMessage(e))
    },
  })

  function validateForm(): boolean {
    const v: Record<string, string> = {}
    if (!form.customer_id) v.customer_id = '공급업체를 선택해주세요'
    for (const it of form.items) {
      if (!it.product_id) { v.items = '모든 품목의 상품을 선택해주세요'; break }
      if (!it.qty || Number(it.qty) <= 0) { v.items = '수량은 0보다 커야 합니다'; break }
      if (!it.unit_price || Number(it.unit_price) < 0) { v.items = '단가를 입력해주세요'; break }
    }
    setErrs(v)
    return Object.keys(v).length === 0
  }

  function openCreate() {
    setForm({ ...emptyForm, order_date: new Date().toISOString().slice(0, 10), items: [{ ...emptyItem }] })
    setErrs({})
    setModal({ mode: 'create' })
  }

  function openEdit(p: PurchaseFull) {
    setForm({
      customer_id: String(p.customer_id),
      order_date: p.order_date ?? '', expected_date: p.expected_date ?? '', memo: p.memo ?? '',
      items: p.items.map((it) => ({
        product_id: it.product_id, description: it.description ?? '',
        qty: String(it.qty), unit_price: String(it.unit_price),
      })),
    })
    setErrs({})
    setModal({ mode: 'edit', purchase: p })
  }

  const rows = useMemo(() => listQuery.data?.items ?? [], [listQuery.data])
  const products = productsQuery.data?.items ?? []
  const suppliers = suppliersQuery.data?.items ?? []
  const preview = previewAmounts(form.items)

  function setItem(idx: number, patch: Partial<ItemRow>) {
    const items = form.items.map((it, i) => {
      if (i !== idx) return it
      const next = { ...it, ...patch }
      if (patch.product_id) {
        const p = products.find((pr) => pr.id === patch.product_id)
        if (p) {
          if (!next.unit_price) next.unit_price = String(p.cost ?? p.price)
          if (!next.description) next.description = p.name
        }
      }
      return next
    })
    setForm({ ...form, items })
  }

  function receiveProgress(p: PurchaseFull) {
    const total = p.items.reduce((s, it) => s + Number(it.qty), 0)
    const received = p.items.reduce((s, it) => s + Number(it.received_qty ?? 0), 0)
    if (total === 0) return 0
    return Math.round((received / total) * 100)
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-800">매입·발주 관리</h1>
          <p className="mt-1 text-sm text-slate-500">발주서 작성부터 확정, 부분 입고까지 관리합니다</p>
        </div>
        {canWrite && <Button onClick={openCreate}>+ 발주서 작성</Button>}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Select value={statusFilter} onChange={(e) => { setPage(1); setStatusFilter(e.target.value) }}>
          <option value="">전체 상태</option>
          {Object.entries(STATUS_LABEL).map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </Select>
      </div>

      {listQuery.isLoading && <Spinner />}
      {listQuery.isError && <ErrorState error={listQuery.error} onRetry={() => listQuery.refetch()} />}
      {listQuery.data && (
        <>
          <DataTable
            columns={[
              { key: 'doc_no', label: '발주 번호', render: (r: PurchaseFull) => (
                <span className="font-mono text-xs font-medium text-slate-800">{r.doc_no}</span>
              )},
              { key: 'supplier_name', label: '공급업체', render: (r: PurchaseFull) => r.supplier_name ?? '-' },
              { key: 'order_date', label: '발주일', render: (r: PurchaseFull) => formatDate(r.order_date) },
              { key: 'expected_date', label: '입고 예정일', render: (r: PurchaseFull) => formatDate(r.expected_date) },
              { key: 'total_amount', label: '합계', className: 'text-right', render: (r: PurchaseFull) => (
                <span className="font-medium">{formatKRW(r.total_amount)}</span>
              )},
              { key: 'status', label: '상태', render: (r: PurchaseFull) => <StatusBadge status={r.status} /> },
              { key: 'progress', label: '입고 진행률', render: (r: PurchaseFull) => {
                const pct = receiveProgress(r)
                return (
                  <div className="flex items-center gap-1">
                    <div className="h-1.5 w-14 rounded bg-slate-200">
                      <div className="h-1.5 rounded bg-blue-500" style={{ width: `${pct}%` }} />
                    </div>
                    <span className="text-xs text-slate-500">{pct}%</span>
                  </div>
                )
              }},
            ]}
            rows={rows}
            empty="등록된 발주가 없습니다"
            onRowClick={(r) => setDetailId(r.id)}
          />
          <Pagination page={page} size={PAGE_SIZE} total={listQuery.data.total} onPage={setPage} />
        </>
      )}

      {/* 등록/수정 모달 */}
      <Modal
        open={modal !== null}
        title={modal?.mode === 'edit' ? '발주서 수정' : '발주서 작성'}
        onClose={() => { if (!saveMutation.isPending) setModal(null) }}
      >
        <div className="space-y-3">
          <Field label="공급업체 *" hint={errs.customer_id}>
            <Select value={form.customer_id} onChange={(e) => setForm({ ...form, customer_id: e.target.value })}>
              <option value="">공급업체 선택</option>
              {suppliers.map((c: Customer) => <option key={c.id} value={c.id}>{c.name}</option>)}
            </Select>
          </Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="발주일">
              <Input type="date" value={form.order_date} onChange={(e) => setForm({ ...form, order_date: e.target.value })} />
            </Field>
            <Field label="입고 예정일">
              <Input type="date" value={form.expected_date} onChange={(e) => setForm({ ...form, expected_date: e.target.value })} />
            </Field>
          </div>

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
        <PurchaseDetailModal
          purchaseId={detailId}
          wsId={wsId!}
          canWrite={canWrite}
          purchase={detailQuery.data}
          isLoading={detailQuery.isLoading}
          onClose={() => setDetailId(null)}
          onEdit={(p) => { setDetailId(null); openEdit(p) }}
          onAction={(kind, p) => setConfirming({ kind, purchase: p })}
          onReceive={(p) => { setReceiptKey(newIdemKey()); setDetailId(null); setReceiving(p) }}
        />
      )}

      <ConfirmDialog
        open={confirming !== null}
        title={confirming?.kind === 'confirm' ? '발주 확정' : '발주 취소'}
        message={
          confirming?.kind === 'confirm'
            ? `${confirming.purchase.doc_no} 발주서를 확정하시겠습니까? 확정 후에는 품목을 수정할 수 없습니다.`
            : `${confirming?.purchase.doc_no} 발주를 취소하시겠습니까? 입고 이력이 있으면 취소되지 않습니다.`
        }
        confirmLabel={confirming?.kind === 'confirm' ? '확정' : '발주 취소'}
        danger={confirming?.kind === 'cancel'}
        onConfirm={() => confirming && !actionMutation.isPending && actionMutation.mutate(confirming)}
        onCancel={() => setConfirming(null)}
      />

      {/* 입고 모달 */}
      {receiving && (
        <ReceiveModal
          purchase={receiving}
          wsId={wsId!}
          idemKey={receiptKey}
          onClose={() => setReceiving(null)}
          onDone={() => { setReceiving(null); invalidate() }}
        />
      )}
    </div>
  )
}

/* ── 발주 상세 모달 ─────────────────────────────────── */

function PurchaseDetailModal({ purchaseId, wsId, canWrite, purchase, isLoading, onClose, onEdit, onAction, onReceive }: {
  purchaseId: number
  wsId: number
  canWrite: boolean
  purchase: PurchaseFull | undefined
  isLoading: boolean
  onClose: () => void
  onEdit: (p: PurchaseFull) => void
  onAction: (kind: 'confirm' | 'cancel', p: PurchaseFull) => void
  onReceive: (p: PurchaseFull) => void
}) {
  const receiptsQuery = useQuery({
    queryKey: ['purchases', wsId, 'receipts', purchaseId],
    queryFn: () => listReceipts(purchaseId),
    enabled: !!purchase,
  })

  return (
    <Modal open title={`발주 상세 — ${purchase?.doc_no ?? ''}`} onClose={onClose}>
      {isLoading && <Spinner />}
      {purchase && (
        <div className="space-y-4 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={purchase.status} />
            <span className="text-slate-500">{purchase.supplier_name}</span>
            <span className="text-slate-400">발주일 {formatDate(purchase.order_date)}</span>
            <span className="text-slate-400">예정일 {formatDate(purchase.expected_date)}</span>
          </div>

          <table className="w-full text-xs">
            <thead>
              <tr className="border-b text-left text-slate-500">
                <th className="py-1">품목</th><th className="py-1 text-right">발주</th>
                <th className="py-1 text-right">입고</th><th className="py-1 text-right">잔여</th>
                <th className="py-1 text-right">금액</th>
              </tr>
            </thead>
            <tbody>
              {purchase.items.map((it: PurchaseItem) => (
                <tr key={it.id} className="border-b border-slate-100">
                  <td className="py-1.5">{it.description}</td>
                  <td className="py-1.5 text-right">{formatQty(it.qty)}</td>
                  <td className="py-1.5 text-right">{formatQty(it.received_qty)}</td>
                  <td className="py-1.5 text-right">{formatQty(it.remaining_qty)}</td>
                  <td className="py-1.5 text-right">{formatKRW(it.amount)}</td>
                </tr>
              ))}
            </tbody>
          </table>

          <div className="text-right text-sm">
            <div>공급가액 {formatKRW(purchase.supply_amount)} + 부가세 {formatKRW(purchase.tax_amount)}</div>
            <div className="font-bold">합계 {formatKRW(purchase.total_amount)}</div>
          </div>

          {/* 입고 이력 */}
          <div>
            <h4 className="mb-1 text-xs font-semibold text-slate-600">입고 이력</h4>
            {(receiptsQuery.data ?? []).length === 0
              ? <p className="text-xs text-slate-400">입고 이력이 없습니다</p>
              : (receiptsQuery.data ?? []).map((r) => (
                <div key={r.id} className="text-xs text-slate-600">
                  {formatDate(r.received_date)} — {r.items.length}개 품목 입고 {r.memo ? `(${r.memo})` : ''}
                </div>
              ))}
          </div>

          {canWrite && (
            <div className="flex flex-wrap justify-end gap-2 border-t pt-3">
              {purchase.status === 'draft' && (
                <>
                  <Button variant="secondary" onClick={() => onEdit(purchase)}>발주서 수정</Button>
                  <Button onClick={() => onAction('confirm', purchase)}>발주 확정</Button>
                </>
              )}
              {['ordered', 'partially_received'].includes(purchase.status) && (
                <Button onClick={() => onReceive(purchase)}>입고 등록</Button>
              )}
              {['draft', 'ordered'].includes(purchase.status) && (
                <Button variant="danger" onClick={() => onAction('cancel', purchase)}>발주 취소</Button>
              )}
            </div>
          )}
        </div>
      )}
    </Modal>
  )
}

/* ── 부분 입고 모달 ─────────────────────────────────── */

function ReceiveModal({ purchase, wsId, idemKey, onClose, onDone }: {
  purchase: PurchaseFull
  wsId: number
  idemKey: string
  onClose: () => void
  onDone: () => void
}) {
  const [receivedDate, setReceivedDate] = useState(() => new Date().toISOString().slice(0, 10))
  const [memo, setMemo] = useState('')
  const [qtys, setQtys] = useState<Record<number, string>>({})
  const [err, setErr] = useState('')

  // 최신 상태로 다시 조회 — 상세에서 연 시점과 실제 입고 시점의 잔여 수량 차이 방지
  const freshQuery = useQuery({
    queryKey: ['purchases', wsId, 'detail', purchase.id],
    queryFn: () => getPurchase(purchase.id),
  })
  const current = freshQuery.data ?? purchase

  const mutation = useMutation({
    mutationFn: () => receivePurchase(purchase.id, {
      received_date: receivedDate,
      items: Object.entries(qtys)
        .filter(([, q]) => q && Number(q) > 0)
        .map(([id, q]) => ({ purchase_item_id: Number(id), qty: q })),
      memo: memo || null,
    }, idemKey),
    onSuccess: () => {
      toast.success('입고가 등록되었습니다')
      onDone()
    },
    onError: (e) => toast.error(toUserMessage(e)),
  })

  function submit() {
    const entries = Object.entries(qtys).filter(([, q]) => q && Number(q) > 0)
    if (entries.length === 0) { setErr('입고 수량을 1개 이상 입력해주세요'); return }
    for (const [id, q] of entries) {
      const item = current.items.find((it) => it.id === Number(id))
      if (item && Number(q) > Number(item.remaining_qty ?? 0)) {
        setErr(`'${item.description}'의 잔여 입고 수량(${formatQty(item.remaining_qty)})을 초과할 수 없습니다`)
        return
      }
    }
    setErr('')
    if (!mutation.isPending) mutation.mutate()
  }

  function fillAll() {
    const next: Record<number, string> = {}
    for (const it of current.items) {
      if (Number(it.remaining_qty ?? 0) > 0) next[it.id!] = String(it.remaining_qty)
    }
    setQtys(next)
  }

  return (
    <Modal open title={`입고 등록 — ${purchase.doc_no}`} onClose={() => { if (!mutation.isPending) onClose() }}>
      <div className="space-y-3">
        <div className="flex items-center justify-between">
          <span className="text-sm text-slate-600">품목별 이번 입고 수량을 입력합니다</span>
          <Button variant="secondary" className="px-2 py-1 text-xs" onClick={fillAll}>잔여 전체 입고</Button>
        </div>
        {err && <p className="text-xs text-red-600">{err}</p>}
        <table className="w-full text-xs">
          <thead>
            <tr className="border-b text-left text-slate-500">
              <th className="py-1">품목</th><th className="py-1 text-right">발주</th>
              <th className="py-1 text-right">기입고</th><th className="py-1 text-right">잔여</th>
              <th className="py-1 text-right">이번 입고</th>
            </tr>
          </thead>
          <tbody>
            {current.items.map((it) => {
              const done = Number(it.remaining_qty ?? 0) <= 0
              return (
                <tr key={it.id} className="border-b border-slate-100">
                  <td className="py-1.5">{it.description}</td>
                  <td className="py-1.5 text-right">{formatQty(it.qty)}</td>
                  <td className="py-1.5 text-right">{formatQty(it.received_qty)}</td>
                  <td className="py-1.5 text-right">{formatQty(it.remaining_qty)}</td>
                  <td className="py-1.5 text-right">
                    {done
                      ? <span className="text-xs text-emerald-600">완료</span>
                      : (
                        <Input
                          className="ml-auto w-16 px-1 py-0.5 text-right text-xs"
                          inputMode="decimal"
                          value={qtys[it.id!] ?? ''}
                          placeholder="0"
                          onChange={(e) => setQtys({ ...qtys, [it.id!]: e.target.value })}
                        />
                      )}
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>
        <Field label="입고 날짜 *">
          <Input type="date" value={receivedDate} onChange={(e) => setReceivedDate(e.target.value)} />
        </Field>
        <Field label="메모">
          <Input value={memo} onChange={(e) => setMemo(e.target.value)} />
        </Field>
        <div className="flex justify-end gap-2 pt-2">
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>취소</Button>
          <Button onClick={submit} disabled={mutation.isPending}>
            {mutation.isPending ? '등록 중…' : '입고 등록'}
          </Button>
        </div>
      </div>
    </Modal>
  )
}
