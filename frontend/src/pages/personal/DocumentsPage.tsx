/** 개인 문서함 — 메타데이터 관리. 실제 파일 업로드는 4단계에서 연결(미연결 상태 명시, 가짜 다운로드 없음) */
import { useMemo, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { toUserMessage } from '@/api/errors'
import {
  createDocument, deleteDocument, listDocuments, updateDocument,
  type PersonalDoc,
} from '@/api/personal'
import {
  Button, ConfirmDialog, DataTable, ErrorState, Field, Input, Modal,
  Pagination, Select, Spinner, toast,
} from '@/components/ui'
import { formatDate } from '@/lib/format'
import { roleAtLeast } from '@/lib/menus'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'

const PAGE_SIZE = 20

const DOC_CATEGORIES = ['계약서', '영수증', '신분증', '자격증', '보험', '기타']

interface FormState {
  title: string; doc_category: string; doc_date: string; description: string; tags: string[]
}
const emptyForm: FormState = { title: '', doc_category: '', doc_date: '', description: '', tags: [] }

export default function DocumentsPage() {
  const { current } = useCurrentWorkspace()
  const wsId = current?.id
  const canWrite = current ? roleAtLeast(current.role, 'member') : false
  const queryClient = useQueryClient()

  const [page, setPage] = useState(1)
  const [categoryFilter, setCategoryFilter] = useState('')
  const [q, setQ] = useState('')
  const [search, setSearch] = useState('')
  const [tagQ, setTagQ] = useState('')
  const [tagSearch, setTagSearch] = useState('')
  const [modal, setModal] = useState<{ mode: 'create' } | { mode: 'edit'; doc: PersonalDoc } | null>(null)
  const [deleting, setDeleting] = useState<PersonalDoc | null>(null)
  const [detail, setDetail] = useState<PersonalDoc | null>(null)
  const [form, setForm] = useState<FormState>(emptyForm)
  const [tagInput, setTagInput] = useState('')
  const [err, setErr] = useState('')

  const filterParams = {
    page, size: PAGE_SIZE,
    doc_category: categoryFilter || undefined,
    tag: tagSearch || undefined,
  }

  const listQuery = useQuery({
    queryKey: ['personal-documents', wsId, filterParams],
    queryFn: () => listDocuments(filterParams),
    enabled: !!wsId,
  })

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['personal-documents', wsId] })
    queryClient.invalidateQueries({ queryKey: [String(wsId)] }) // 홈 화면을 포함한 해당 워크스페이스 쿼리 전체 갱신
  }

  const saveMutation = useMutation({
    mutationFn: () => {
      const body = {
        title: form.title.trim(),
        doc_category: form.doc_category || null,
        doc_date: form.doc_date || null,
        description: form.description || null,
        tags: form.tags,
      }
      if (modal?.mode === 'edit') return updateDocument(modal.doc.id, body)
      return createDocument(body)
    },
    onSuccess: () => {
      toast.success(modal?.mode === 'edit' ? '문서가 수정되었습니다' : '문서가 등록되었습니다')
      setModal(null)
      invalidate()
    },
    onError: (e) => toast.error(toUserMessage(e)),
  })

  const deleteMutation = useMutation({
    mutationFn: (d: PersonalDoc) => deleteDocument(d.id),
    onSuccess: () => {
      toast.success('문서가 삭제되었습니다')
      setDeleting(null)
      setDetail(null)
      invalidate()
    },
    onError: (e) => {
      setDeleting(null)
      toast.error(toUserMessage(e))
    },
  })

  function openCreate() {
    setForm({ ...emptyForm, tags: [] })
    setTagInput('')
    setErr('')
    setModal({ mode: 'create' })
  }

  function openEdit(d: PersonalDoc) {
    setForm({
      title: d.title, doc_category: d.doc_category ?? '', doc_date: d.doc_date ?? '',
      description: d.description ?? '', tags: [...d.tags],
    })
    setTagInput('')
    setErr('')
    setModal({ mode: 'edit', doc: d })
  }

  function addTag() {
    const tag = tagInput.trim()
    if (!tag) return
    if (form.tags.includes(tag)) { setErr('이미 추가된 태그입니다'); return }
    if (form.tags.length >= 20) { setErr('태그는 20개까지 추가할 수 있습니다'); return }
    setForm({ ...form, tags: [...form.tags, tag] })
    setTagInput('')
    setErr('')
  }

  const rows = useMemo(() => {
    const items = listQuery.data?.items ?? []
    if (!search) return items
    const lower = search.toLowerCase()
    return items.filter((d) => d.title.toLowerCase().includes(lower) || (d.description ?? '').toLowerCase().includes(lower))
  }, [listQuery.data, search])

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-bold text-slate-800">개인 문서함</h1>
          <p className="mt-1 text-sm text-slate-500">문서 정보를 등록하고 관리합니다. 파일 업로드는 4단계에서 연결됩니다</p>
        </div>
        {canWrite && <Button onClick={openCreate}>+ 문서 등록</Button>}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Select value={categoryFilter} onChange={(e) => { setPage(1); setCategoryFilter(e.target.value) }} className="w-28">
          <option value="">전체 유형</option>
          {DOC_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
        </Select>
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); setSearch(q) }}>
          <Input placeholder="제목·설명 검색" value={q} onChange={(e) => setQ(e.target.value)} className="w-40" />
          <Button type="submit" variant="secondary">검색</Button>
        </form>
        <form className="flex gap-2" onSubmit={(e) => { e.preventDefault(); setPage(1); setTagSearch(tagQ) }}>
          <Input placeholder="태그 검색 (한글 가능)" value={tagQ} onChange={(e) => setTagQ(e.target.value)} className="w-36" />
          <Button type="submit" variant="secondary">태그</Button>
        </form>
        {tagSearch && (
          <button type="button" className="text-xs text-blue-600 hover:underline"
            onClick={() => { setTagSearch(''); setTagQ('') }}>
            태그 필터 해제: {tagSearch} ✕
          </button>
        )}
      </div>

      {listQuery.isLoading && <Spinner />}
      {listQuery.isError && <ErrorState error={listQuery.error} onRetry={() => listQuery.refetch()} />}
      {listQuery.data && (
        <>
          <DataTable
            columns={[
              { key: 'title', label: '제목', render: (r: PersonalDoc) => (
                <span className="font-medium text-slate-800">{r.title}</span>
              )},
              { key: 'doc_category', label: '유형', render: (r: PersonalDoc) => r.doc_category ?? '-' },
              { key: 'tags', label: '태그', render: (r: PersonalDoc) => (
                <div className="flex flex-wrap gap-1">
                  {r.tags.length === 0 && <span className="text-slate-400">-</span>}
                  {r.tags.slice(0, 3).map((t) => (
                    <span key={t} className="rounded-full bg-slate-100 px-1.5 py-0.5 text-xs text-slate-600">{t}</span>
                  ))}
                  {r.tags.length > 3 && <span className="text-xs text-slate-400">+{r.tags.length - 3}</span>}
                </div>
              )},
              { key: 'doc_date', label: '문서 날짜', render: (r: PersonalDoc) => formatDate(r.doc_date) },
              { key: 'file', label: '파일', render: (r: PersonalDoc) => (
                r.file_id
                  ? <span className="text-xs text-emerald-600">연결됨</span>
                  : <span className="text-xs text-slate-400">미연결 (4단계 지원 예정)</span>
              )},
              { key: 'created_at', label: '등록일', render: (r: PersonalDoc) => formatDate(r.created_at) },
            ]}
            rows={rows}
            empty="등록된 문서가 없습니다"
            onRowClick={(r) => setDetail(r)}
          />
          <Pagination page={page} size={PAGE_SIZE} total={listQuery.data.total} onPage={setPage} />
        </>
      )}

      {/* 상세 모달 */}
      <Modal open={detail !== null} title={`문서 상세 — ${detail?.title ?? ''}`} onClose={() => setDetail(null)}>
        {detail && (
          <div className="space-y-3 text-sm">
            <div className="grid grid-cols-2 gap-2 text-xs text-slate-500">
              <div>유형: <span className="text-slate-700">{detail.doc_category ?? '-'}</span></div>
              <div>문서 날짜: <span className="text-slate-700">{formatDate(detail.doc_date)}</span></div>
              <div>등록일: <span className="text-slate-700">{formatDate(detail.created_at)}</span></div>
              <div>만료일: <span className="text-slate-700">{formatDate(detail.expires_at)}</span></div>
            </div>
            {detail.description && <p className="rounded-lg bg-slate-50 p-2 text-slate-600">{detail.description}</p>}
            {detail.tags.length > 0 && (
              <div className="flex flex-wrap gap-1">
                {detail.tags.map((t) => (
                  <span key={t} className="rounded-full bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{t}</span>
                ))}
              </div>
            )}
            <div className="rounded-lg border border-dashed border-slate-200 p-3 text-xs text-slate-400">
              {detail.file_id
                ? '파일이 연결되어 있습니다'
                : '파일이 연결되지 않았습니다. 파일 업로드·다운로드·미리보기는 4단계에서 지원될 예정입니다.'}
            </div>
            {canWrite && (
              <div className="flex justify-end gap-2 border-t pt-3">
                <Button variant="secondary" onClick={() => { setDetail(null); openEdit(detail) }}>수정</Button>
                <Button variant="danger" onClick={() => setDeleting(detail)}>삭제</Button>
              </div>
            )}
          </div>
        )}
      </Modal>

      {/* 등록/수정 모달 */}
      <Modal open={modal !== null} title={modal?.mode === 'edit' ? '문서 수정' : '문서 등록'}
        onClose={() => { if (!saveMutation.isPending) setModal(null) }}>
        <div className="space-y-3">
          {err && <p className="text-xs text-red-600">{err}</p>}
          <Field label="제목 *">
            <Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
          </Field>
          <div className="grid grid-cols-2 gap-2">
            <Field label="문서 유형">
              <Select value={form.doc_category} onChange={(e) => setForm({ ...form, doc_category: e.target.value })}>
                <option value="">선택 안 함</option>
                {DOC_CATEGORIES.map((c) => <option key={c} value={c}>{c}</option>)}
              </Select>
            </Field>
            <Field label="문서 날짜">
              <Input type="date" value={form.doc_date} onChange={(e) => setForm({ ...form, doc_date: e.target.value })} />
            </Field>
          </div>
          <Field label="설명·메모">
            <Input value={form.description} onChange={(e) => setForm({ ...form, description: e.target.value })} />
          </Field>
          <Field label="태그 (한글 가능, 최대 20개)">
            <div className="flex gap-2">
              <Input value={tagInput} onChange={(e) => setTagInput(e.target.value)}
                onKeyDown={(e) => { if (e.key === 'Enter') { e.preventDefault(); addTag() } }}
                placeholder="태그 입력 후 추가" />
              <Button type="button" variant="secondary" onClick={addTag}>추가</Button>
            </div>
            {form.tags.length > 0 && (
              <div className="mt-2 flex flex-wrap gap-1">
                {form.tags.map((t) => (
                  <span key={t} className="flex items-center gap-1 rounded-full bg-blue-50 px-2 py-0.5 text-xs text-blue-700">
                    {t}
                    <button type="button" className="text-blue-400 hover:text-blue-600"
                      onClick={() => setForm({ ...form, tags: form.tags.filter((x) => x !== t) })}>✕</button>
                  </span>
                ))}
              </div>
            )}
          </Field>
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
        title="문서 삭제"
        message={`'${deleting?.title}' 문서를 삭제하시겠습니까?`}
        confirmLabel="삭제"
        danger
        onConfirm={() => deleting && !deleteMutation.isPending && deleteMutation.mutate(deleting)}
        onCancel={() => setDeleting(null)}
      />
    </div>
  )
}
