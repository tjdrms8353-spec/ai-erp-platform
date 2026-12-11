/** 개인 할 일 관리 — 목록·등록·수정·삭제·완료/재개. 서버 응답 확인 후에만 상태 반영(낙관적 업데이트 없음) */
import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { toUserMessage } from '@/api/errors'
import {
  completeTodo, createTodo, deleteTodo, listTodosFull, reopenTodo, updateTodo,
  type PersonalTodoItem,
} from '@/api/personal'
import {
  Button, ConfirmDialog, ErrorState, Field, Input, Modal,
  Pagination, Select, Spinner, toast,
} from '@/components/ui'
import { formatDate, formatDateTime } from '@/lib/format'
import { roleAtLeast } from '@/lib/menus'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'

const PAGE_SIZE = 20

const PRIORITY_LABEL: Record<string, string> = { low: '낮음', normal: '보통', high: '높음' }
const PRIORITY_STYLE: Record<string, string> = {
  low: 'bg-slate-100 text-slate-500',
  normal: 'bg-blue-50 text-blue-600',
  high: 'bg-red-50 text-red-600',
}

interface FormState { title: string; description: string; due_date: string; priority: string }
const emptyForm: FormState = { title: '', description: '', due_date: '', priority: 'normal' }

export default function TodosPage() {
  const { current } = useCurrentWorkspace()
  const wsId = current?.id
  const canWrite = current ? roleAtLeast(current.role, 'member') : false
  const queryClient = useQueryClient()

  const [page, setPage] = useState(1)
  const [statusFilter, setStatusFilter] = useState('')
  const [q, setQ] = useState('')
  const [search, setSearch] = useState('')
  const [modal, setModal] = useState<{ mode: 'create' } | { mode: 'edit'; todo: PersonalTodoItem } | null>(null)
  const [deleting, setDeleting] = useState<PersonalTodoItem | null>(null)
  const [form, setForm] = useState<FormState>(emptyForm)
  const [err, setErr] = useState('')
  // 완료/재개 처리 중인 항목 — 중복 클릭 방지
  const [pendingIds, setPendingIds] = useState<Set<number>>(new Set())

  const listQuery = useQuery({
    queryKey: ['personal-todos', wsId, page, statusFilter],
    queryFn: () => listTodosFull({ page, size: PAGE_SIZE, status: statusFilter || undefined }),
    enabled: !!wsId,
  })

  // 건수는 서버에서 상태별로 조회(현재 페이지 합산 아님)
  const pendingCountQuery = useQuery({
    queryKey: ['personal-todos', wsId, 'count', 'pending'],
    queryFn: () => listTodosFull({ page: 1, size: 1, status: 'pending' }),
    enabled: !!wsId,
  })
  const doneCountQuery = useQuery({
    queryKey: ['personal-todos', wsId, 'count', 'done'],
    queryFn: () => listTodosFull({ page: 1, size: 1, status: 'done' }),
    enabled: !!wsId,
  })

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['personal-todos', wsId] })
    queryClient.invalidateQueries({ queryKey: [String(wsId)] }) // 홈 화면을 포함한 해당 워크스페이스 쿼리 전체 갱신
  }

  const saveMutation = useMutation({
    mutationFn: () => {
      const body = {
        title: form.title.trim(),
        description: form.description || null,
        due_date: form.due_date || null,
        priority: form.priority,
      }
      if (modal?.mode === 'edit') return updateTodo(modal.todo.id, body)
      return createTodo(body)
    },
    onSuccess: () => {
      toast.success(modal?.mode === 'edit' ? '할 일이 수정되었습니다' : '할 일이 등록되었습니다')
      setModal(null)
      invalidate()
    },
    onError: (e) => toast.error(toUserMessage(e)),
  })

  const deleteMutation = useMutation({
    mutationFn: (t: PersonalTodoItem) => deleteTodo(t.id),
    onSuccess: () => {
      toast.success('할 일이 삭제되었습니다')
      setDeleting(null)
      invalidate()
    },
    onError: (e) => {
      setDeleting(null)
      toast.error(toUserMessage(e))
    },
  })

  const toggleMutation = useMutation({
    mutationFn: (t: PersonalTodoItem) => (t.status === 'done' ? reopenTodo(t.id) : completeTodo(t.id)),
    onMutate: (t) => setPendingIds((prev) => new Set(prev).add(t.id)),
    onSuccess: (_d, t) => {
      toast.success(t.status === 'done' ? '할 일이 재개되었습니다' : '할 일을 완료했습니다')
      invalidate()
    },
    // 실패 시 상태 유지 — 서버 응답 없이 완료 표시하지 않음
    onError: (e) => toast.error(toUserMessage(e)),
    onSettled: (_d, _e, t) => setPendingIds((prev) => {
      const next = new Set(prev)
      next.delete(t.id)
      return next
    }),
  })

  function openCreate() {
    setForm({ ...emptyForm })
    setErr('')
    setModal({ mode: 'create' })
  }

  function openEdit(t: PersonalTodoItem) {
    setForm({
      title: t.title, description: t.description ?? '',
      due_date: t.due_date ?? '', priority: t.priority,
    })
    setErr('')
    setModal({ mode: 'edit', todo: t })
  }

  const rows = useMemo(() => {
    const items = listQuery.data?.items ?? []
    if (!search) return items
    const lower = search.toLowerCase()
    return items.filter((t) => t.title.toLowerCase().includes(lower) || (t.description ?? '').toLowerCase().includes(lower))
  }, [listQuery.data, search])

  const today = new Date().toISOString().slice(0, 10)

  function isOverdue(t: PersonalTodoItem) {
    return t.status === 'pending' && t.due_date && t.due_date < today
  }

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-800">할 일 관리</h1>
          <p className="mt-1 text-sm text-slate-500">
            미완료 {pendingCountQuery.data?.total ?? '…'}건 · 완료 {doneCountQuery.data?.total ?? '…'}건
          </p>
        </div>
        {canWrite && <Button onClick={openCreate}>+ 할 일 등록</Button>}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Select value={statusFilter} onChange={(e) => { setPage(1); setStatusFilter(e.target.value) }} className="w-28">
          <option value="">전체</option>
          <option value="pending">미완료</option>
          <option value="done">완료</option>
        </Select>
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); setSearch(q) }}>
          <Input placeholder="제목·설명 검색" value={q} onChange={(e) => setQ(e.target.value)} className="w-48" />
          <Button type="submit" variant="secondary">검색</Button>
        </form>
      </div>

      {listQuery.isLoading && <Spinner />}
      {listQuery.isError && <ErrorState error={listQuery.error} onRetry={() => listQuery.refetch()} />}
      {listQuery.data && (
        <>
          <div className="space-y-2">
            {rows.length === 0 && (
              <p className="rounded-lg border border-slate-200 bg-white py-10 text-center text-sm text-slate-400">
                할 일이 없습니다
              </p>
            )}
            {rows.map((t) => (
              <div key={t.id} className={`flex items-start gap-3 rounded-lg border bg-white p-3 ${
                isOverdue(t) ? 'border-red-200' : 'border-slate-200'
              }`}>
                {canWrite ? (
                  <button
                    type="button"
                    disabled={pendingIds.has(t.id)}
                    onClick={() => !pendingIds.has(t.id) && toggleMutation.mutate(t)}
                    className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded border transition-colors ${
                      t.status === 'done'
                        ? 'border-emerald-500 bg-emerald-500 text-white'
                        : 'border-slate-300 hover:border-emerald-400'
                    } disabled:opacity-40`}
                    aria-label={t.status === 'done' ? '재개' : '완료'}
                  >
                    {t.status === 'done' && '✓'}
                  </button>
                ) : (
                  <span className={`mt-0.5 flex h-5 w-5 shrink-0 items-center justify-center rounded border ${
                    t.status === 'done' ? 'border-emerald-500 bg-emerald-500 text-white' : 'border-slate-300'
                  }`}>
                    {t.status === 'done' && '✓'}
                  </span>
                )}
                <div className="min-w-0 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className={`text-sm font-medium ${t.status === 'done' ? 'text-slate-400 line-through' : 'text-slate-800'}`}>
                      {t.title}
                    </span>
                    <span className={`rounded-full px-1.5 py-0.5 text-xs ${PRIORITY_STYLE[t.priority] ?? PRIORITY_STYLE.normal}`}>
                      {PRIORITY_LABEL[t.priority] ?? t.priority}
                    </span>
                    {isOverdue(t) && (
                      <span className="rounded-full bg-red-50 px-1.5 py-0.5 text-xs text-red-600">기한 지남</span>
                    )}
                  </div>
                  {t.description && <p className="mt-0.5 text-xs text-slate-500">{t.description}</p>}
                  <div className="mt-1 flex flex-wrap gap-3 text-xs text-slate-400">
                    {t.due_date && <span>마감 {formatDate(t.due_date)}</span>}
                    {t.status === 'done' && t.completed_at && <span>완료 {formatDateTime(t.completed_at)}</span>}
                  </div>
                </div>
                {canWrite && (
                  <div className="flex shrink-0 gap-1">
                    <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => openEdit(t)}>수정</Button>
                    <Button variant="danger" className="px-2 py-1 text-xs" onClick={() => setDeleting(t)}>삭제</Button>
                  </div>
                )}
              </div>
            ))}
          </div>
          <Pagination page={page} size={PAGE_SIZE} total={listQuery.data.total} onPage={setPage} />
        </>
      )}

      {/* 등록/수정 모달 */}
      <Modal open={modal !== null} title={modal?.mode === 'edit' ? '할 일 수정' : '할 일 등록'}
        onClose={() => { if (!saveMutation.isPending) setModal(null) }}>
        <div className="space-y-3">
          {err && <p className="text-xs text-red-600">{err}</p>}
          <Field label="제목 *">
            <Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          </Field>
          <Field label="설명">
            <Input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="마감일">
              <Input type="date" value={form.due_date} onChange={(e) => setForm({ ...form, due_date: e.target.value })} />
            </Field>
            <Field label="우선순위">
              <Select value={form.priority} onChange={(e) => setForm({ ...form, priority: e.target.value })}>
                <option value="low">낮음</option>
                <option value="normal">보통</option>
                <option value="high">높음</option>
              </Select>
            </Field>
          </div>
          <div className="flex justify-end gap-2 pt-2">
            <Button variant="secondary" onClick={() => setModal(null)} disabled={saveMutation.isPending}>취소</Button>
            <Button disabled={saveMutation.isPending}
              onClick={() => {
                if (!form.title.trim()) { setErr('제목을 입력해주세요'); return }
                setErr('')
                if (!saveMutation.isPending) saveMutation.mutate()
              }}>
              {saveMutation.isPending ? '저장 중…' : '저장'}
            </Button>
          </div>
        </div>
      </Modal>

      <ConfirmDialog
        open={deleting !== null}
        title="할 일 삭제"
        message={`'${deleting?.title}' 할 일을 삭제하시겠습니까?`}
        confirmLabel="삭제"
        danger
        onConfirm={() => deleting && !deleteMutation.isPending && deleteMutation.mutate(deleting)}
        onCancel={() => setDeleting(null)}
      />
    </div>
  )
}
