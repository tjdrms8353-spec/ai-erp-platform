/** 거래처 관리 — 목록·검색·필터·등록·수정·삭제(참조 보호·비활성화 대안) */
import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import {
  createCustomer, deleteCustomer, listCustomers, updateCustomer,
  type Customer, type CustomerPayload,
} from '@/api/b2b'
import { toUserMessage } from '@/api/errors'
import {
  Button, ConfirmDialog, DataTable, ErrorState, Field, Input, Modal,
  Pagination, Select, Spinner, toast,
} from '@/components/ui'
import { roleAtLeast } from '@/lib/menus'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'

const PAGE_SIZE = 20

const TYPE_LABEL: Record<string, string> = { corp: '법인', individual: '개인' }

interface FormState {
  name: string; type: string; relation: string; biz_no: string; ceo: string
  email: string; phone: string; address: string; memo: string; is_active: boolean
}

const emptyForm: FormState = {
  name: '', type: 'corp', relation: '', biz_no: '', ceo: '', email: '', phone: '', address: '', memo: '', is_active: true,
}

function toForm(c: Customer): FormState {
  return {
    name: c.name, type: c.type, relation: c.relation ?? '', biz_no: c.biz_no ?? '', ceo: c.ceo ?? '',
    email: c.email ?? '', phone: c.phone ?? '', address: c.address ?? '',
    memo: c.memo ?? '', is_active: c.is_active,
  }
}

function validate(f: FormState): Record<string, string> {
  const errs: Record<string, string> = {}
  if (!f.name.trim()) errs.name = '거래처명을 입력해주세요'
  if (f.email && !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(f.email)) errs.email = '이메일 형식이 올바르지 않습니다'
  return errs
}

export default function CustomersPage() {
  const { current } = useCurrentWorkspace()
  const wsId = current?.id
  const canWrite = current ? roleAtLeast(current.role, 'member') : false
  const queryClient = useQueryClient()

  const [page, setPage] = useState(1)
  const [q, setQ] = useState('')
  const [search, setSearch] = useState('')
  const [typeFilter, setTypeFilter] = useState('')
  const [activeFilter, setActiveFilter] = useState('')
  const [modal, setModal] = useState<{ mode: 'create' } | { mode: 'edit'; customer: Customer } | null>(null)
  const [deleting, setDeleting] = useState<Customer | null>(null)
  const [form, setForm] = useState<FormState>(emptyForm)
  const [errs, setErrs] = useState<Record<string, string>>({})

  const listQuery = useQuery({
    queryKey: ['customers', wsId, page, search, typeFilter, activeFilter],
    queryFn: () => listCustomers({
      page, size: PAGE_SIZE,
      q: search || undefined,
      type: typeFilter || undefined,
      is_active: activeFilter === '' ? undefined : activeFilter === 'true',
    }),
    enabled: !!wsId,
  })

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['customers', wsId] })

  const saveMutation = useMutation({
    mutationFn: async () => {
      const payload: CustomerPayload = {
        name: form.name.trim(), type: form.type,
        relation: (form.relation || null) as Customer['relation'],
        biz_no: form.biz_no || null, ceo: form.ceo || null,
        email: form.email || null, phone: form.phone || null,
        address: form.address || null, memo: form.memo || null,
        is_active: form.is_active,
      }
      if (modal?.mode === 'edit') return updateCustomer(modal.customer.id, payload)
      return createCustomer(payload)
    },
    onSuccess: () => {
      toast.success(modal?.mode === 'edit' ? '거래처 정보가 수정되었습니다' : '거래처가 등록되었습니다')
      setModal(null)
      invalidate()
    },
    onError: (e) => toast.error(toUserMessage(e)),
  })

  const deleteMutation = useMutation({
    mutationFn: (id: number) => deleteCustomer(id),
    onSuccess: () => {
      toast.success('거래처가 삭제되었습니다')
      setDeleting(null)
      invalidate()
    },
    onError: (e) => {
      setDeleting(null)
      const err = e as { code?: string }
      if (err.code === 'CUSTOMER_HAS_TRANSACTIONS') {
        toast.error('매출·매입 이력이 있어 삭제할 수 없습니다. 대신 비활성화해주세요.')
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

  function openEdit(c: Customer) {
    setForm(toForm(c))
    setErrs({})
    setModal({ mode: 'edit', customer: c })
  }

  function submit() {
    const v = validate(form)
    setErrs(v)
    if (Object.keys(v).length > 0 || saveMutation.isPending) return
    saveMutation.mutate()
  }

  const rows = useMemo(() => listQuery.data?.items ?? [], [listQuery.data])

  const modalInitial = modal?.mode === 'edit' ? toForm(modal.customer) : emptyForm

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-800">거래처 관리</h1>
          <p className="mt-1 text-sm text-slate-500">고객사와 공급업체 정보를 관리합니다</p>
        </div>
        {canWrite && <Button onClick={openCreate}>+ 거래처 등록</Button>}
      </div>

      {/* 검색·필터 */}
      <div className="flex flex-wrap items-center gap-2">
        <form
          className="flex gap-2"
          onSubmit={(e) => { e.preventDefault(); setPage(1); setSearch(q) }}
        >
          <Input
            placeholder="거래처명 검색"
            value={q}
            onChange={(e) => setQ(e.target.value)}
            className="w-52"
          />
          <Button type="submit" variant="secondary">검색</Button>
        </form>
        <Select value={typeFilter} onChange={(e) => { setPage(1); setTypeFilter(e.target.value) }}>
          <option value="">전체 유형</option>
          <option value="corp">법인</option>
          <option value="individual">개인</option>
        </Select>
        <Select value={activeFilter} onChange={(e) => { setPage(1); setActiveFilter(e.target.value) }}>
          <option value="">전체 상태</option>
          <option value="true">활성</option>
          <option value="false">비활성</option>
        </Select>
      </div>

      {listQuery.isLoading && <Spinner />}
      {listQuery.isError && (
        <ErrorState error={listQuery.error} onRetry={() => listQuery.refetch()} />
      )}
      {listQuery.data && (
        <>
          <DataTable
            columns={[
              { key: 'name', label: '거래처명', render: (r: Customer) => (
                <span className="font-medium text-slate-800">{r.name}</span>
              )},
              { key: 'type', label: '유형', render: (r: Customer) => TYPE_LABEL[r.type] ?? r.type },
              { key: 'biz_no', label: '사업자등록번호', render: (r: Customer) => r.biz_no ?? '-' },
              { key: 'relation', label: '거래 관계', render: (r: Customer) => (
                r.relation === 'customer' ? '고객사'
                : r.relation === 'supplier' ? '공급업체'
                : r.relation === 'both' ? '겸용'
                : '-'
              )},
              { key: 'ceo', label: '대표자', render: (r: Customer) => r.ceo ?? '-' },
              { key: 'phone', label: '연락처', render: (r: Customer) => r.phone ?? '-' },
              { key: 'is_active', label: '상태', render: (r: Customer) => (
                r.is_active
                  ? <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs text-emerald-700">활성</span>
                  : <span className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-500">비활성</span>
              )},
              ...(canWrite ? [{
                key: 'actions', label: '작업', render: (r: Customer) => (
                  <div className="flex gap-1" onClick={(e) => e.stopPropagation()}>
                    <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => openEdit(r)}>수정</Button>
                    <Button variant="danger" className="px-2 py-1 text-xs" onClick={() => setDeleting(r)}>삭제</Button>
                  </div>
                ),
              }] : []),
            ]}
            rows={rows}
            empty="등록된 거래처가 없습니다"
            onRowClick={canWrite ? openEdit : undefined}
          />
          <Pagination page={page} size={PAGE_SIZE} total={listQuery.data.total} onPage={setPage} />
        </>
      )}

      {/* 등록/수정 모달 */}
      <Modal
        open={modal !== null}
        title={modal?.mode === 'edit' ? '거래처 수정' : '거래처 등록'}
        onClose={() => {
          if (saveMutation.isPending) return
          if (JSON.stringify(form) !== JSON.stringify(modalInitial)) {
            if (!window.confirm('변경 내용이 저장되지 않습니다. 닫으시겠습니까?')) return
          }
          setModal(null)
        }}
      >
        <div className="space-y-3">
          <Field label="거래처명 *" hint={errs.name}>
            <Input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
          </Field>
          <Field label="유형">
            <Select value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value })}>

              <option value="corp">법인</option>
              <option value="individual">개인</option>
            </Select>
          </Field>
          <Field label="거래 관계">
            <Select value={form.relation} onChange={(e) => setForm({ ...form, relation: e.target.value })}>
              <option value="">미지정</option>
              <option value="customer">고객사</option>
              <option value="supplier">공급업체</option>
              <option value="both">고객사·공급업체 겸용</option>
            </Select>
          </Field>
          <Field label="사업자등록번호">
            <Input value={form.biz_no} onChange={(e) => setForm({ ...form, biz_no: e.target.value })} placeholder="000-00-00000" />
          </Field>
          <Field label="대표자">
            <Input value={form.ceo} onChange={(e) => setForm({ ...form, ceo: e.target.value })} />
          </Field>
          <Field label="연락처">
            <Input value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
          </Field>
          <Field label="이메일" hint={errs.email}>
            <Input value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} />
          </Field>
          <Field label="주소">
            <Input value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} />
          </Field>
          <Field label="메모">
            <Input value={form.memo} onChange={(e) => setForm({ ...form, memo: e.target.value })} />
          </Field>
          {modal?.mode === 'edit' && (
            <label className="flex items-center gap-2 text-sm text-slate-600">
              <input
                type="checkbox"
                checked={form.is_active}
                onChange={(e) => setForm({ ...form, is_active: e.target.checked })}
              />
              활성 상태
            </label>
          )}
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setModal(null)} disabled={saveMutation.isPending}>취소</Button>
            <Button onClick={submit} disabled={saveMutation.isPending}>
              {saveMutation.isPending ? '저장 중…' : '저장'}
            </Button>
          </div>
        </div>
      </Modal>

      {/* 삭제 확인 */}
      <ConfirmDialog
        open={deleting !== null}
        title="거래처 삭제"
        message={`'${deleting?.name}' 거래처를 삭제하시겠습니까? 매출·매입 이력이 있는 거래처는 삭제되지 않습니다.`}
        confirmLabel="삭제"
        danger
        onConfirm={() => deleting && deleteMutation.mutate(deleting.id)}
        onCancel={() => setDeleting(null)}
      />
    </div>
  )
}
