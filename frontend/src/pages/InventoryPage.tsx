/** 재고 관리 — 현황·변동 이력·수동 조정. 미관리 상품은 수량이 아닌 '관리 대상 아님' 표시 */
import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  adjustStock, listInventory, listMovements, listProducts,
  type Movement, type Product,
} from '@/api/b2b'
import { toUserMessage } from '@/api/errors'
import {
  Button, ConfirmDialog, DataTable, ErrorState, Field, Input, Modal,
  Pagination, Select, Spinner, toast,
} from '@/components/ui'
import { formatDateTime, formatQty } from '@/lib/format'
import { roleAtLeast } from '@/lib/menus'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'
import { newIdemKey } from '@/pages/SalesPage'

const PAGE_SIZE = 20

const MOVEMENT_LABEL: Record<string, string> = { in: '입고', out: '출고', adjust: '조정' }
const REF_LABEL: Record<string, string> = {
  purchase_receipt: '매입 입고', sale: '매출 출고', manual_adjustment: '수동 조정',
}

export default function InventoryPage() {
  const { current } = useCurrentWorkspace()
  const wsId = current?.id
  const canWrite = current ? roleAtLeast(current.role, 'member') : false
  const queryClient = useQueryClient()

  const [tab, setTab] = useState<'stock' | 'movements'>('stock')
  const [movPage, setMovPage] = useState(1)
  const [q, setQ] = useState('')
  const [search, setSearch] = useState('')
  const [adjusting, setAdjusting] = useState<Product | null>(null)
  const [adjDirection, setAdjDirection] = useState<'increase' | 'decrease'>('increase')
  const [adjQty, setAdjQty] = useState('')
  const [adjReason, setAdjReason] = useState('')
  const [adjErr, setAdjErr] = useState('')
  const [confirmAdj, setConfirmAdj] = useState(false)
  const [adjKey, setAdjKey] = useState(newIdemKey)

  const productsQuery = useQuery({
    queryKey: ['products', wsId, 'all'],
    queryFn: () => listProducts({ size: 200 }),
    enabled: !!wsId,
  })

  // 재고는 1회 조회 후 join — 실패를 0으로 표시하지 않음
  const invQuery = useQuery({
    queryKey: ['inventory', wsId],
    queryFn: listInventory,
    enabled: !!wsId,
  })

  const movementsQuery = useQuery({
    queryKey: ['inventory', wsId, 'movements', movPage],
    queryFn: () => listMovements({ page: movPage, size: PAGE_SIZE }),
    enabled: !!wsId && tab === 'movements',
  })

  const stockByProduct = useMemo(() => {
    const map = new Map<number, number>()
    if (!invQuery.data) return map
    for (const item of invQuery.data) {
      map.set(item.product_id, (map.get(item.product_id) ?? 0) + Number(item.quantity))
    }
    return map
  }, [invQuery.data])

  const rows = useMemo(() => {
    const items = productsQuery.data?.items ?? []
    if (!search) return items
    const lower = search.toLowerCase()
    return items.filter((p) => p.name.toLowerCase().includes(lower) || p.sku.toLowerCase().includes(lower))
  }, [productsQuery.data, search])

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['inventory', wsId] })
    queryClient.invalidateQueries({ queryKey: ['products', wsId] })
    queryClient.invalidateQueries({ queryKey: [String(wsId)] }) // 홈 포함 워크스페이스 쿼리 전체 갱신 — 홈 키는 [String(wsId), ...] 형식
  }

  const adjustMutation = useMutation({
    mutationFn: () => {
      const signed = adjDirection === 'increase' ? adjQty : `-${adjQty}`
      return adjustStock({ product_id: adjusting!.id, qty: signed, reason: adjReason }, adjKey)
    },
    onSuccess: () => {
      toast.success('재고가 조정되었습니다')
      setConfirmAdj(false)
      setAdjusting(null)
      setAdjKey(newIdemKey())
      invalidate()
    },
    onError: (e) => {
      setConfirmAdj(false)
      toast.error(toUserMessage(e))
    },
  })

  function openAdjust(p: Product) {
    setAdjusting(p)
    setAdjDirection('increase')
    setAdjQty('')
    setAdjReason('')
    setAdjErr('')
    setAdjKey(newIdemKey())
  }

  function submitAdjust() {
    if (!adjQty || Number(adjQty) <= 0) { setAdjErr('조정 수량은 0보다 커야 합니다'); return }
    if (!adjReason.trim()) { setAdjErr('조정 사유를 입력해주세요'); return }
    const current = stockByProduct.get(adjusting!.id) ?? 0
    if (adjDirection === 'decrease' && Number(adjQty) > current) {
      setAdjErr(`현재 재고(${formatQty(current)})보다 많이 차감할 수 없습니다`)
      return
    }
    setAdjErr('')
    setConfirmAdj(true)
  }

  const currentStock = adjusting ? (stockByProduct.get(adjusting.id) ?? 0) : 0
  const afterStock = adjusting
    ? currentStock + (adjDirection === 'increase' ? Number(adjQty) || 0 : -(Number(adjQty) || 0))
    : 0

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold text-slate-800">재고 관리</h1>
        <p className="mt-1 text-sm text-slate-500">재고 현황과 변동 이력을 확인하고 수동 조정합니다</p>
      </div>

      {/* 탭 */}
      <div className="flex gap-1 border-b border-slate-200">
        {([['stock', '재고 현황'], ['movements', '변동 이력']] as const).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setTab(key)}
            className={`px-4 py-2 text-sm font-medium transition-colors ${
              tab === key
                ? 'border-b-2 border-blue-600 text-blue-600'
                : 'text-slate-500 hover:text-slate-700'
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      {tab === 'stock' && (
        <>
          <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); setSearch(q) }}>
            <Input placeholder="상품명·상품코드 검색" value={q} onChange={(e) => setQ(e.target.value)} className="w-56" />
            <Button type="submit" variant="secondary">검색</Button>
          </form>

          {productsQuery.isLoading && <Spinner />}
          {productsQuery.isError && <ErrorState error={productsQuery.error} onRetry={() => productsQuery.refetch()} />}
          {productsQuery.data && (
            <DataTable
              columns={[
                { key: 'sku', label: '상품코드', render: (r: Product) => (
                  <span className="font-mono text-xs text-slate-600">{r.sku}</span>
                )},
                { key: 'name', label: '상품명', render: (r: Product) => (
                  <span className="font-medium text-slate-800">{r.name}</span>
                )},
                { key: 'unit', label: '단위', render: (r: Product) => r.unit ?? '-' },
                { key: 'stock', label: '현재 재고', className: 'text-right', render: (r: Product) => {
                  if (!r.track_inventory) {
                    return <span className="text-xs text-slate-400">관리 대상 아님</span>
                  }
                  if (invQuery.isError) return <span className="text-xs text-slate-400">조회 실패</span>
                  if (invQuery.isLoading) return <span className="text-xs text-slate-400">…</span>
                  return <span className="font-medium">{formatQty(stockByProduct.get(r.id) ?? 0)}</span>
                }},
                { key: 'safety_stock', label: '안전 재고', className: 'text-right', render: (r: Product) => (
                  r.track_inventory ? formatQty(r.safety_stock) : '-'
                )},
                { key: 'state', label: '상태', render: (r: Product) => {
                  if (!r.track_inventory) return <span className="text-xs text-slate-400">-</span>
                  if (invQuery.isError || invQuery.isLoading) return null
                  const qty = stockByProduct.get(r.id) ?? 0
                  if (qty <= 0) return <span className="rounded-full bg-red-50 px-2 py-0.5 text-xs text-red-600">재고 없음</span>
                  if (qty <= r.safety_stock) return <span className="rounded-full bg-amber-50 px-2 py-0.5 text-xs text-amber-600">안전재고 이하</span>
                  return <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs text-emerald-600">정상</span>
                }},
                ...(canWrite ? [{
                  key: 'actions', label: '작업', render: (r: Product) => (
                    r.track_inventory
                      ? <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => openAdjust(r)}>재고 조정</Button>
                      : null
                  ),
                }] : []),
              ]}
              rows={rows}
              empty="등록된 상품이 없습니다"
            />
          )}
        </>
      )}

      {tab === 'movements' && (
        <>
          {movementsQuery.isLoading && <Spinner />}
          {movementsQuery.isError && <ErrorState error={movementsQuery.error} onRetry={() => movementsQuery.refetch()} />}
          {movementsQuery.data && (
            <>
              <DataTable
                columns={[
                  { key: 'moved_at', label: '변동 일시', render: (r: Movement) => formatDateTime(r.moved_at) },
                  { key: 'product_name', label: '상품', render: (r: Movement) => (
                    <span className="font-medium text-slate-800">{r.product_name ?? `#${r.product_id}`}</span>
                  )},
                  { key: 'movement_type', label: '유형', render: (r: Movement) => MOVEMENT_LABEL[r.movement_type] ?? r.movement_type },
                  { key: 'qty', label: '수량', className: 'text-right', render: (r: Movement) => (
                    Number(r.qty) >= 0
                      ? <span className="text-emerald-600">+{formatQty(r.qty)}</span>
                      : <span className="text-red-600">{formatQty(r.qty)}</span>
                  )},
                  { key: 'ref_type', label: '관련 기록', render: (r: Movement) => (
                    r.ref_type ? `${REF_LABEL[r.ref_type] ?? r.ref_type}${r.ref_id ? ` #${r.ref_id}` : ''}` : '-'
                  )},
                ]}
                rows={movementsQuery.data.items}
                empty="재고 변동 이력이 없습니다"
              />
              <Pagination page={movPage} size={PAGE_SIZE} total={movementsQuery.data.total} onPage={setMovPage} />
            </>
          )}
        </>
      )}

      {/* 수동 조정 모달 */}
      <Modal open={adjusting !== null} title={`재고 조정 — ${adjusting?.name ?? ''}`}
        onClose={() => { if (!adjustMutation.isPending) setAdjusting(null) }}>
        <div className="space-y-3">
          <div className="rounded-lg bg-slate-50 px-3 py-2 text-sm">
            현재 재고: <strong>{formatQty(currentStock)}</strong>
            {adjQty && Number(adjQty) > 0 && (
              <span className="ml-2 text-slate-500">→ 조정 후 예상: <strong>{formatQty(afterStock)}</strong></span>
            )}
          </div>
          <Field label="조정 방향 *">
            <Select value={adjDirection} onChange={(e) => setAdjDirection(e.target.value as 'increase' | 'decrease')}>
              <option value="increase">증가</option>
              <option value="decrease">감소</option>
            </Select>
          </Field>
          <Field label="조정 수량 *" hint={adjErr}>
            <Input value={adjQty} inputMode="decimal" onChange={(e) => setAdjQty(e.target.value)} placeholder="0" />
          </Field>
          <Field label="조정 사유 *">
            <Input value={adjReason} onChange={(e) => setAdjReason(e.target.value)} placeholder="예: 파손 폐기, 실사 오차 정정" />
          </Field>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setAdjusting(null)} disabled={adjustMutation.isPending}>취소</Button>
            <Button onClick={submitAdjust} disabled={adjustMutation.isPending}>조정</Button>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={confirmAdj}
        title="재고 조정 확인"
        message={`${adjusting?.name}의 재고를 ${adjDirection === 'increase' ? '증가' : '감소'} ${adjQty}개 조정하시겠습니까? (사유: ${adjReason})`}
        confirmLabel="조정 확정"
        onConfirm={() => !adjustMutation.isPending && adjustMutation.mutate()}
        onCancel={() => setConfirmAdj(false)}
      />
    </div>
  )
}
