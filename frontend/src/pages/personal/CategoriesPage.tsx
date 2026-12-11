/** 개인 카테고리 관리 — 수입/지출 구분, 시스템 카테고리 보호, 사용자 정의 등록·수정·비활성화 */
import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { toUserMessage } from '@/api/errors'
import {
  createCategory, listCategories, updateCategory, type PersonalCategory,
} from '@/api/personal'
import {
  Button, ConfirmDialog, ErrorState, Field, Input, Modal, Select, Spinner, toast,
} from '@/components/ui'
import { roleAtLeast } from '@/lib/menus'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'

export default function CategoriesPage() {
  const { current } = useCurrentWorkspace()
  const wsId = current?.id
  const canWrite = current ? roleAtLeast(current.role, 'member') : false
  const queryClient = useQueryClient()

  const [modal, setModal] = useState<{ mode: 'create' } | { mode: 'edit'; category: PersonalCategory } | null>(null)
  const [deactivating, setDeactivating] = useState<PersonalCategory | null>(null)
  const [name, setName] = useState('')
  const [type, setType] = useState<'income' | 'expense'>('expense')
  const [err, setErr] = useState('')

  const categoriesQuery = useQuery({
    queryKey: ['personal-categories', wsId],
    queryFn: listCategories,
    enabled: !!wsId,
  })

  const invalidate = () => queryClient.invalidateQueries({ queryKey: ['personal-categories', wsId] })

  const saveMutation = useMutation({
    mutationFn: () => {
      if (modal?.mode === 'edit') return updateCategory(modal.category.id, { name: name.trim() })
      return createCategory({ name: name.trim(), type })
    },
    onSuccess: () => {
      toast.success(modal?.mode === 'edit' ? '카테고리가 수정되었습니다' : '카테고리가 등록되었습니다')
      setModal(null)
      invalidate()
    },
    onError: (e) => toast.error(toUserMessage(e)),
  })

  const deactivateMutation = useMutation({
    mutationFn: (c: PersonalCategory) => updateCategory(c.id, { is_active: false }),
    onSuccess: () => {
      toast.success('카테고리가 비활성화되었습니다')
      setDeactivating(null)
      invalidate()
    },
    onError: (e) => {
      setDeactivating(null)
      toast.error(toUserMessage(e))
    },
  })

  function submit() {
    if (!name.trim()) { setErr('카테고리명을 입력해주세요'); return }
    setErr('')
    if (!saveMutation.isPending) saveMutation.mutate()
  }

  const grouped = useMemo(() => {
    const items = categoriesQuery.data ?? []
    return {
      income: items.filter((c) => c.type === 'income'),
      expense: items.filter((c) => c.type === 'expense'),
    }
  }, [categoriesQuery.data])

  function CategoryTable({ title, items }: { title: string; items: PersonalCategory[] }) {
    return (
      <div className="rounded-lg border border-slate-200 bg-white">
        <div className="border-b border-slate-100 px-4 py-2 text-sm font-semibold text-slate-700">{title}</div>
        <ul className="divide-y divide-slate-100">
          {items.length === 0 && <li className="px-4 py-3 text-sm text-slate-400">카테고리가 없습니다</li>}
          {items.map((c) => (
            <li key={c.id} className="flex items-center justify-between px-4 py-2.5">
              <div className="flex items-center gap-2">
                <span className={`text-sm ${c.is_active ? 'text-slate-800' : 'text-slate-400 line-through'}`}>{c.name}</span>
                {c.is_system && (
                  <span className="rounded-full bg-blue-50 px-1.5 py-0.5 text-xs text-blue-600">기본</span>
                )}
                {!c.is_active && (
                  <span className="rounded-full bg-slate-100 px-1.5 py-0.5 text-xs text-slate-500">비활성</span>
                )}
              </div>
              {canWrite && !c.is_system && (
                <div className="flex gap-1">
                  <Button variant="secondary" className="px-2 py-1 text-xs"
                    onClick={() => { setName(c.name); setType(c.type); setErr(''); setModal({ mode: 'edit', category: c }) }}>
                    수정
                  </Button>
                  {c.is_active && (
                    <Button variant="danger" className="px-2 py-1 text-xs" onClick={() => setDeactivating(c)}>비활성화</Button>
                  )}
                </div>
              )}
              {canWrite && c.is_system && (
                <span className="text-xs text-slate-400">기본 카테고리는 변경할 수 없습니다</span>
              )}
            </li>
          ))}
        </ul>
      </div>
    )
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-800">카테고리 관리</h1>
          <p className="mt-1 text-sm text-slate-500">수입·지출 분류를 관리합니다. 기본 카테고리는 보호됩니다</p>
        </div>
        {canWrite && (
          <Button onClick={() => { setName(''); setType('expense'); setErr(''); setModal({ mode: 'create' }) }}>
            + 카테고리 등록
          </Button>
        )}
      </div>

      {categoriesQuery.isLoading && <Spinner />}
      {categoriesQuery.isError && <ErrorState error={categoriesQuery.error} onRetry={() => categoriesQuery.refetch()} />}
      {categoriesQuery.data && (
        <div className="grid gap-4 md:grid-cols-2">
          <CategoryTable title="수입 카테고리" items={grouped.income} />
          <CategoryTable title="지출 카테고리" items={grouped.expense} />
        </div>
      )}

      <Modal open={modal !== null} title={modal?.mode === 'edit' ? '카테고리 수정' : '카테고리 등록'}
        onClose={() => { if (!saveMutation.isPending) setModal(null) }}>
        <div className="space-y-3">
          {err && <p className="text-xs text-red-600">{err}</p>}
          <Field label="카테고리명 *">
            <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="예: 용돈, 구독료" />
          </Field>
          {modal?.mode === 'create' && (
            <Field label="유형 *">
              <Select value={type} onChange={(e) => setType(e.target.value as 'income' | 'expense')}>
                <option value="expense">지출</option>
                <option value="income">수입</option>
              </Select>
            </Field>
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
        title="카테고리 비활성화"
        message={`'${deactivating?.name}' 카테고리를 비활성화하시겠습니까? 신규 거래에서 선택할 수 없게 됩니다.`}
        confirmLabel="비활성화"
        danger
        onConfirm={() => deactivating && !deactivateMutation.isPending && deactivateMutation.mutate(deactivating)}
        onCancel={() => setDeactivating(null)}
      />
    </div>
  )
}
