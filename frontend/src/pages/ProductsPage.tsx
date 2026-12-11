/** 상품 관리 — 목록·검색·등록·수정·삭제(참조 보호) + 재고 요약(재고 API 실패 시 별도 표시) */
import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  createProduct, deleteProduct, listInventory, listProducts, updateProduct,
  type Product, type ProductPayload,
} from '@/api/b2b'
import { toUserMessage } from '@/api/errors'
import {
  Button, ConfirmDialog, DataTable, ErrorState, Field, Input, Modal,
  Pagination, Select, Spinner, toast,
} from '@/components/ui'
import { formatKRW, formatQty } from '@/lib/format'
import { roleAtLeast } from '@/lib/menus'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'

const PAGE_SIZE = 20

interface FormState {
  sku: string; name: string; category: string; unit: string
  price: string; cost: string; safety_stock: string
  is_active: boolean; track_inventory: boolean; description: string
}

const emptyForm: FormState = { sku: '', name: '', category: '', unit: 'ea', price: '', cost: '', safety_stock: '0', is_active: true, track_inventory: true, description: '' }

function toForm(p: Product): FormState {
  return {
    sku: p.sku, name: p.name, category: p.category ?? '', unit: p.unit ?? 'ea',
    price: String(p.price ?? ''), cost: p.cost != null ? String(p.cost) : '',
    safety_stock: String(p.safety_stock ?? 0),
    is_active: p.is_active, track_inventory: p.track_inventory, description: p.description ?? '',
  }
}

function validate(f: FormState): Record<string, string> {
  const errs: Record<string, string> = {}
  if (!f.sku.trim()) errs.sku = '상품코드를 입력해주세요'
  if (!f.name.trim()) errs.name = '상품명을 입력해주세요'
  if (!f.price) {
    errs.price = '판매 단가를 입력해주세요'
  } else if (!/^\d+(\.\d{1,2})?$/.test(f.price)) {
    errs.price = '금액은 소수점 둘째 자리까지 입력할 수 있습니다'
  }
  if (f.cost && !/^\d+(\.\d{1,2})?$/.test(f.cost)) errs.cost = '금액은 소수점 둘째 자리까지 입력할 수 있습니다'
  if (f.safety_stock && (!/^\d+$/.test(f.safety_stock))) errs.safety_stock = '안전 재고는 0 이상의 정수입니다'
  return errs
}

export default function ProductsPage() {
  const { current } = useCurrentWorkspace()
  const wsId = current?.id
  const canWrite = current ? roleAtLeast(current.role, 'member') : false
  const queryClient = useQueryClient()

  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const [search, setSearch] = useState('')
  const [categoryFilter, setCategoryFilter] = useState('')
  const [modal, setModal] = useState<{ mode: 'create' } | { mode: 'edit'; product: Product } | null>(null)
  const [deleting, setDeleting] = useState<Product | null>(null)
  const [form, setForm] = useState<FormState>(emptyForm)
  const [errs, setErrs] = useState<Record<string, string>>({})

  const listQuery = useQuery({
    queryKey: ['products', wsId, page, search, categoryFilter],
    queryFn: () => listProducts({
      page, size: PAGE_SIZE,
      q: search || undefined,
      category: categoryFilter || undefined,
    }),
    enabled: !!wsId,
  })

  // 재고는 목록 조회 한 번으로 join — 상품별 반복 호출 금지. 실패 시 0이 아닌 별도 표시.
  const invQuery = useQuery({
    queryKey: ['inventory', wsId],
    queryFn: listInventory,
    enabled: !!wsId,
  })

  const stockByProduct = useMemo(() => {
    const map = new Map<number, number>()
    if (!invQuery.data) return map
    for (const item of invQuery.data) {
      map.set(item.product_id, (map.get(item.product_id) ?? 0) + Number(item.quantity))
    }
    return map
  }, [invQuery.data])

  // 분류 필터 옵션 — 현재 목록에서 수집한 분류
  const categories = useMemo(() => {
    const set = new Set<string>()
    for (const p of listQuery.data?.items ?? []) if (p.category) set.add(p.category)
    return [...set]
  }, [listQuery.data])

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['products', wsId] })
    queryClient.invalidateQueries({ queryKey: ['inventory', wsId] })
  }

  const saveMutation = useMutation({
    mutationFn: async () => {
      const payload: ProductPayload = {
        sku: form.sku.trim(), name: form.name.trim(),
        category: form.category || null, unit: form.unit || null,
        price: form.price, cost: form.cost || null,
        safety_stock: Number(form.safety_stock || 0),
        is_active: form.is_active, track_inventory: form.track_inventory,
        description: form.description || null,
      }
      if (modal?.mode === 'edit') return updateProduct(modal.product.id, payload)
      return createProduct(payload)
    },
    onSuccess: () => {
      toast.success(modal?.mode === 'edit' ? '상품 정보가 수정되었습니다' : '상품이 등록되었습니다')
      setModal(null)
      invalidate()
    },
    onError: (e) => {
      const err = e as { code?: string }
      if (err.code === 'DUPLICATE') {
        setErrs((prev) => ({ ...prev, sku: '이미 사용 중인 상품코드입니다' }))
      } else {
        toast.error(toUserMessage(e))
      }
    },
  })

  const deleteMutation = useMutation({
    mutationFn: (id: number) => deleteProduct(id),
    onSuccess: () => {
      toast.success('상품이 삭제되었습니다')
      setDeleting(null)
      invalidate()
    },
    onError: (e) => {
      setDeleting(null)
      const err = e as { code?: string }
      if (err.code === 'PRODUCT_HAS_TRANSACTIONS') {
        toast.error('매출·매입 이력이 있는 상품은 삭제할 수 없습니다.')
      } else {
        toast.error(toUserMessage(e))
      }
    },
  })

  function openCreate() {
    setForm(emptyForm)
    setErrs({})
    setModal({ mode: 'create' })
  }

  function openEdit(p: Product) {
    setForm(toForm(p))
    setErrs({})
    setModal({ mode: 'edit', product: p })
  }

  function submit() {
    const v = validate(form)
    setErrs(v)
    if (Object.keys(v).length > 0 || saveMutation.isPending) return
    saveMutation.mutate()
  }

  const rows = useMemo(() => listQuery.data?.items ?? [], [listQuery.data])
  const modalInitial = modal?.mode === 'edit' ? toForm(modal.product) : emptyForm

  function stockCell(productId: number) {
    if (invQuery.isError) return <span className="text-xs text-slate-400">조회 실패</span>
    if (invQuery.isLoading) return <span className="text-xs text-slate-400">…</span>
    const qty = stockByProduct.get(productId) ?? 0
    return <span>{formatQty(qty)}</span>
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-800">상품 관리</h1>
          <p className="mt-1 text-sm text-slate-500">상품 정보와 단가를 관리합니다. 재고 수량은 재고 메뉴에서 조정합니다.</p>
        </div>
        {canWrite && <Button onClick={openCreate}>+ 상품 등록</Button>}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <form
          className="flex gap-2"
          onSubmit={(e) => { e.preventDefault(); setPage(1); setSearch(q) }}
        >
          <Input
            placeholder="상품명·상품코드 검색"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            className="w-56"
          />
          <Button type="submit" variant="secondary">검색</Button>
        </form>
        {categories.length > 0 && (
          <Select value={categoryFilter} onChange={(e) => { setPage(1); setCategoryFilter(e.target.value) }}>
            <option value="">전체 분류</option>
            {categories.map((c) => <option key={c} value={c}>{c}</option>)}
          </Select>
        )}
      </div>

      {listQuery.isLoading && <Spinner />}
      {listQuery.isError && <ErrorState error={listQuery.error} onRetry={() => listQuery.refetch()} />}
      {listQuery.data && (
        <>
          <DataTable
            columns={[
              { key: 'sku', label: '상품코드', render: (r: Product) => (
                <span className="font-mono text-xs text-slate-600">{r.sku}</span>
              )},
              { key: 'name', label: '상품명', render: (r: Product) => (
                <>
                  <span className="font-medium text-slate-800">{r.name}</span>
                  {!r.is_active && <span className="ml-1 rounded-full bg-slate-100 px-1.5 py-0.5 text-xs text-slate-500">비활성</span>}
                </>
              )},
              { key: 'category', label: '분류', render: (r: Product) => r.category ?? '-' },
              { key: 'cost', label: '매입 단가', className: 'text-right', render: (r: Product) => formatKRW(r.cost) },
              { key: 'price', label: '판매 단가', className: 'text-right', render: (r: Product) => formatKRW(r.price) },
              { key: 'unit', label: '단위', render: (r: Product) => r.unit ?? '-' },
              { key: 'stock', label: '현재 재고', className: 'text-right', render: (r: Product) => stockCell(r.id) },
              ...(canWrite ? [{
                key: 'actions', label: '작업', render: (r: Product) => (
                  <div className="flex gap-1" onClick={(e) => e.stopPropagation()}>
                    <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => openEdit(r)}>수정</Button>
                    <Button variant="danger" className="px-2 py-1 text-xs" onClick={() => setDeleting(r)}>삭제</Button>
                  </div>
                ),
              }] : []),
            ]}
            rows={rows}
            empty="등록된 상품이 없습니다"
            onRowClick={canWrite ? openEdit : undefined}
          />
          <Pagination page={page} size={PAGE_SIZE} total={listQuery.data.total} onPage={setPage} />
        </>
      )}

      <Modal
        open={modal !== null}
        title={modal?.mode === 'edit' ? '상품 수정' : '상품 등록'}
        onClose={() => {
          if (saveMutation.isPending) return
          if (JSON.stringify(form) !== JSON.stringify(modalInitial)) {
            if (!window.confirm('변경 내용이 저장되지 않습니다. 닫으시겠습니까?')) return
          }
          setModal(null)
        }}
      >
        <div className="space-y-3">
          <Field label="상품코드 *" hint={errs.sku}>
            <Input value={form.sku} onChange={(e) => setForm({ ...form, sku: e.target.value })} />
          </Field>
          <Field label="상품명 *" hint={errs.name}>
            <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </Field>
          <Field label="분류">
            <Input value={form.category} onChange={(e) => setForm({ ...form, category: e.target.value })} placeholder="예: 사무용품" />
          </Field>
          <Field label="단위">
            <Select value={form.unit} onChange={(e) => setForm({ ...form, unit: e.target.value })}>
              <option value="ea">개(ea)</option>
              <option value="box">박스(box)</option>
              <option value="set">세트(set)</option>
              <option value="kg">kg</option>
              <option value="m">m</option>
            </Select>
          </Field>
          <Field label="판매 단가 *" hint={errs.price}>
            <Input
              value={form.price}
              inputMode="decimal"
              onChange={(e) => setForm({ ...form, price: e.target.value })}
              placeholder="0"
            />
          </Field>
          <Field label="매입 단가" hint={errs.cost}>
            <Input
              value={form.cost}
              inputMode="decimal"
              onChange={(e) => setForm({ ...form, cost: e.target.value })}
              placeholder="0"
            />
          </Field>
          <Field label="안전 재고 기준" hint={errs.safety_stock}>
            <Input
              value={form.safety_stock}
              inputMode="numeric"
              onChange={(e) => setForm({ ...form, safety_stock: e.target.value })}
            />
          </Field>
          <div className="flex flex-wrap gap-4">
            <label className="flex items-center gap-2 text-sm text-slate-700">
              <input type="checkbox" checked={form.is_active}
                onChange={(e) => setForm({ ...form, is_active: e.target.checked })} />
              활성 상품 (비활성 시 신규 거래 불가)
            </label>
            <label className="flex items-center gap-2 text-sm text-slate-700">
              <input type="checkbox" checked={form.track_inventory}
                onChange={(e) => setForm({ ...form, track_inventory: e.target.checked })} />
              재고 관리 대상
            </label>
          </div>
          <Field label="상품 설명">
            <Input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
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
        title="상품 삭제"
        message={`'${deleting?.name}' 상품을 삭제하시겠습니까? 매출·매입 이력이 있는 상품은 삭제되지 않습니다.`}
        confirmLabel="삭제"
        danger
        onConfirm={() => deleting && deleteMutation.mutate(deleting.id)}
        onCancel={() => setDeleting(null)}
      />
    </div>
  )
}
