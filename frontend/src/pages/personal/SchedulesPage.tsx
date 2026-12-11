/** 개인 일정 관리 — 월간 캘린더(CSS 그리드, 외부 라이브러리 미도입: 단순 월간 그리드로 충분하고 의존성 최소화 원칙)
 * 서버는 UTC 저장, 화면은 브라우저 로컬(한국) 시간으로 표시. 기간 겹침 조회로 월 경계 일정 누락 방지 */
import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { toUserMessage } from '@/api/errors'
import {
  createSchedule, deleteSchedule, listSchedulesFull, updateSchedule,
  type PersonalScheduleItem,
} from '@/api/personal'
import {
  Button, ConfirmDialog, ErrorState, Field, Input, Modal, Spinner, toast,
} from '@/components/ui'
import { roleAtLeast } from '@/lib/menus'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'

const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토']

function pad(n: number) { return String(n).padStart(2, '0') }
function dateKey(d: Date) { return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}` }
function parseLocal(s: string) { return new Date(s) }
function toLocalInput(d: Date) { return `${dateKey(d)}T${pad(d.getHours())}:${pad(d.getMinutes())}` }

interface FormState {
  title: string; description: string; start: string; end: string; all_day: boolean; memo: string
}
const emptyForm: FormState = { title: '', description: '', start: '', end: '', all_day: false, memo: '' }

export default function SchedulesPage() {
  const { current } = useCurrentWorkspace()
  const wsId = current?.id
  const canWrite = current ? roleAtLeast(current.role, 'member') : false
  const queryClient = useQueryClient()

  const today = useMemo(() => new Date(), [])
  const [viewYear, setViewYear] = useState(today.getFullYear())
  const [viewMonth, setViewMonth] = useState(today.getMonth()) // 0-based
  const [selected, setSelected] = useState(dateKey(today))
  const [modal, setModal] = useState<{ mode: 'create' } | { mode: 'edit'; schedule: PersonalScheduleItem } | null>(null)
  const [deleting, setDeleting] = useState<PersonalScheduleItem | null>(null)
  const [form, setForm] = useState<FormState>(emptyForm)
  const [errs, setErrs] = useState<Record<string, string>>({})

  // 조회 범위: 캘린더에 보이는 첫 주의 시작~마지막 주의 끝(월 경계 포함) — 기간 겹침 조회로 누락 방지
  const { rangeFrom, rangeTo, weeks } = useMemo(() => {
    const first = new Date(viewYear, viewMonth, 1)
    const startOffset = first.getDay()
    const gridStart = new Date(viewYear, viewMonth, 1 - startOffset)
    const last = new Date(viewYear, viewMonth + 1, 0)
    const endOffset = 6 - last.getDay()
    const gridEnd = new Date(viewYear, viewMonth, last.getDate() + endOffset)
    const wks: Date[][] = []
    const cursor = new Date(gridStart)
    while (cursor <= gridEnd) {
      const week: Date[] = []
      for (let i = 0; i < 7; i++) { week.push(new Date(cursor)); cursor.setDate(cursor.getDate() + 1) }
      wks.push(week)
    }
    return {
      rangeFrom: gridStart,
      rangeTo: new Date(gridEnd.getFullYear(), gridEnd.getMonth(), gridEnd.getDate(), 23, 59, 59),
      weeks: wks,
    }
  }, [viewYear, viewMonth])

  const listQuery = useQuery({
    queryKey: ['personal-schedules', wsId, rangeFrom.toISOString(), rangeTo.toISOString()],
    queryFn: () => listSchedulesFull({
      size: 200,
      from: rangeFrom.toISOString(),
      to: rangeTo.toISOString(),
    }),
    enabled: !!wsId,
  })

  // 날짜별 일정 매핑 — 여러 날 걸친 일정은 각 날짜에 표시
  const byDate = useMemo(() => {
    const map = new Map<string, PersonalScheduleItem[]>()
    for (const s of listQuery.data?.items ?? []) {
      const start = parseLocal(s.start_at)
      const end = s.end_at ? parseLocal(s.end_at) : start
      const cursor = new Date(start.getFullYear(), start.getMonth(), start.getDate())
      const endDay = new Date(end.getFullYear(), end.getMonth(), end.getDate())
      let guard = 0
      while (cursor <= endDay && guard < 62) {
        const key = dateKey(cursor)
        if (!map.has(key)) map.set(key, [])
        map.get(key)!.push(s)
        cursor.setDate(cursor.getDate() + 1)
        guard++
      }
    }
    return map
  }, [listQuery.data])

  const selectedItems = useMemo(
    () => (byDate.get(selected) ?? []).slice().sort((a, b) => a.start_at.localeCompare(b.start_at)),
    [byDate, selected],
  )

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['personal-schedules', wsId] })
    queryClient.invalidateQueries({ queryKey: [String(wsId)] }) // 홈 화면을 포함한 해당 워크스페이스 쿼리 전체 갱신
  }

  const saveMutation = useMutation({
    mutationFn: () => {
      const body = {
        title: form.title.trim(),
        description: form.description || null,
        start_at: new Date(form.start).toISOString(),
        end_at: form.end ? new Date(form.end).toISOString() : null,
        all_day: form.all_day,
        memo: form.memo || null,
      }
      if (modal?.mode === 'edit') return updateSchedule(modal.schedule.id, body)
      return createSchedule(body)
    },
    onSuccess: () => {
      toast.success(modal?.mode === 'edit' ? '일정이 수정되었습니다' : '일정이 등록되었습니다')
      setModal(null)
      invalidate()
    },
    onError: (e) => toast.error(toUserMessage(e)),
  })

  const deleteMutation = useMutation({
    mutationFn: (s: PersonalScheduleItem) => deleteSchedule(s.id),
    onSuccess: () => {
      toast.success('일정이 삭제되었습니다')
      setDeleting(null)
      invalidate()
    },
    onError: (e) => {
      setDeleting(null)
      toast.error(toUserMessage(e))
    },
  })

  function validate(): boolean {
    const v: Record<string, string> = {}
    if (!form.title.trim()) v.title = '제목을 입력해주세요'
    if (!form.start) v.start = '시작 일시를 입력해주세요'
    if (form.start && form.end && new Date(form.end) < new Date(form.start)) {
      v.end = '종료 일시는 시작 일시보다 빠를 수 없습니다'
    }
    setErrs(v)
    return Object.keys(v).length === 0
  }

  function openCreate(dayKey?: string) {
    const base = dayKey ? `${dayKey}T09:00` : toLocalInput(new Date())
    setForm({ ...emptyForm, start: base, end: '' })
    setErrs({})
    setModal({ mode: 'create' })
  }

  function openEdit(s: PersonalScheduleItem) {
    setForm({
      title: s.title, description: s.description ?? '',
      start: toLocalInput(parseLocal(s.start_at)),
      end: s.end_at ? toLocalInput(parseLocal(s.end_at)) : '',
      all_day: s.all_day, memo: s.memo ?? '',
    })
    setErrs({})
    setModal({ mode: 'edit', schedule: s })
  }

  function moveMonth(delta: number) {
    const d = new Date(viewYear, viewMonth + delta, 1)
    setViewYear(d.getFullYear())
    setViewMonth(d.getMonth())
  }

  function formatTime(s: PersonalScheduleItem) {
    if (s.all_day) return '종일'
    const start = parseLocal(s.start_at)
    const time = `${pad(start.getHours())}:${pad(start.getMinutes())}`
    if (!s.end_at) return time
    const end = parseLocal(s.end_at)
    return `${time} ~ ${pad(end.getHours())}:${pad(end.getMinutes())}`
  }

  const todayKey = dateKey(today)

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-800">일정 관리</h1>
          <p className="mt-1 text-sm text-slate-500">개인 일정을 캘린더에서 관리합니다</p>
        </div>
        {canWrite && <Button onClick={() => openCreate(selected)}>+ 일정 등록</Button>}
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        {/* 캘린더 */}
        <div className="rounded-lg border border-slate-200 bg-white p-3 lg:col-span-2">
          <div className="mb-2 flex items-center justify-between">
            <button type="button" className="rounded px-2 py-1 text-slate-500 hover:bg-slate-100" onClick={() => moveMonth(-1)}>‹ 이전</button>
            <div className="flex items-center gap-2">
              <span className="text-sm font-bold text-slate-800">{viewYear}년 {viewMonth + 1}월</span>
              <button type="button" className="rounded border border-slate-200 px-2 py-0.5 text-xs text-slate-500 hover:bg-slate-50"
                onClick={() => { setViewYear(today.getFullYear()); setViewMonth(today.getMonth()); setSelected(todayKey) }}>
                오늘
              </button>
            </div>
            <button type="button" className="rounded px-2 py-1 text-slate-500 hover:bg-slate-100" onClick={() => moveMonth(1)}>다음 ›</button>
          </div>

          <div className="grid grid-cols-7 text-center text-xs font-medium text-slate-400">
            {WEEKDAYS.map((w, i) => (
              <div key={w} className={`py-1 ${i === 0 ? 'text-red-400' : i === 6 ? 'text-blue-400' : ''}`}>{w}</div>
            ))}
          </div>
          {listQuery.isLoading && <Spinner />}
          {listQuery.isError && <ErrorState error={listQuery.error} onRetry={() => listQuery.refetch()} />}
          {listQuery.data && (
            <div className="grid grid-cols-7 gap-px overflow-hidden rounded-lg bg-slate-200">
              {weeks.flat().map((day) => {
                const key = dateKey(day)
                const inMonth = day.getMonth() === viewMonth
                const items = byDate.get(key) ?? []
                const isSelected = key === selected
                const isToday = key === todayKey
                return (
                  <button
                    key={key}
                    type="button"
                    onClick={() => setSelected(key)}
                    className={`flex min-h-[52px] flex-col items-start bg-white p-1 text-left transition-colors sm:min-h-[64px] ${
                      isSelected ? 'ring-2 ring-inset ring-blue-500' : 'hover:bg-slate-50'
                    } ${inMonth ? '' : 'opacity-40'}`}
                  >
                    <span className={`flex h-5 w-5 items-center justify-center rounded-full text-xs ${
                      isToday ? 'bg-blue-600 font-bold text-white' : 'text-slate-600'
                    }`}>
                      {day.getDate()}
                    </span>
                    <div className="mt-0.5 w-full space-y-0.5">
                      {items.slice(0, 2).map((s) => (
                        <div key={s.id} className={`truncate rounded px-1 text-[10px] leading-4 ${
                          s.all_day ? 'bg-violet-100 text-violet-700' : 'bg-blue-100 text-blue-700'
                        }`}>
                          {s.title}
                        </div>
                      ))}
                      {items.length > 2 && <div className="px-1 text-[10px] text-slate-400">+{items.length - 2}</div>}
                    </div>
                  </button>
                )
              })}
            </div>
          )}
        </div>

        {/* 선택 날짜 일정 목록 */}
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <h2 className="mb-3 text-sm font-semibold text-slate-700">
            {selected.slice(5).replace('-', '월 ')}일 일정
          </h2>
          {selectedItems.length === 0 && (
            <p className="py-6 text-center text-sm text-slate-400">등록된 일정이 없습니다</p>
          )}
          <ul className="space-y-2">
            {selectedItems.map((s) => (
              <li key={s.id} className="rounded-lg border border-slate-100 p-2.5">
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-medium text-slate-800">{s.title}</div>
                    <div className="mt-0.5 text-xs text-slate-500">{formatTime(s)}</div>
                    {s.description && <div className="mt-1 text-xs text-slate-400">{s.description}</div>}
                  </div>
                  {canWrite && (
                    <div className="flex shrink-0 gap-1">
                      <Button variant="secondary" className="px-2 py-0.5 text-xs" onClick={() => openEdit(s)}>수정</Button>
                      <Button variant="danger" className="px-2 py-0.5 text-xs" onClick={() => setDeleting(s)}>삭제</Button>
                    </div>
                  )}
                </div>
              </li>
            ))}
          </ul>
        </div>
      </div>

      {/* 등록/수정 모달 */}
      <Modal open={modal !== null} title={modal?.mode === 'edit' ? '일정 수정' : '일정 등록'}
        onClose={() => { if (!saveMutation.isPending) setModal(null) }}>
        <div className="space-y-3">
          <Field label="제목 *" hint={errs.title}>
            <Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          </Field>
          <label className="flex items-center gap-2 text-sm text-slate-700">
            <input type="checkbox" checked={form.all_day} onChange={(e) => setForm({ ...form, all_day: e.target.checked })} />
            종일 일정
          </label>
          <div className="grid grid-cols-2 gap-2">
            <Field label="시작 *" hint={errs.start}>
              <Input type={form.all_day ? 'date' : 'datetime-local'} value={form.all_day ? form.start.slice(0, 10) : form.start}
                onChange={(e) => setForm({ ...form, start: form.all_day ? `${e.target.value}T00:00` : e.target.value })} />
            </Field>
            <Field label="종료" hint={errs.end}>
              <Input type={form.all_day ? 'date' : 'datetime-local'} value={form.all_day ? form.end.slice(0, 10) : form.end}
                onChange={(e) => setForm({ ...form, end: form.all_day ? `${e.target.value}T23:59` : e.target.value })} />
            </Field>
          </div>
          <Field label="설명">
            <Input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </Field>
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
        open={deleting !== null}
        title="일정 삭제"
        message={`'${deleting?.title}' 일정을 삭제하시겠습니까?`}
        confirmLabel="삭제"
        danger
        onConfirm={() => deleting && !deleteMutation.isPending && deleteMutation.mutate(deleting)}
        onCancel={() => setDeleting(null)}
      />
    </div>
  )
}
