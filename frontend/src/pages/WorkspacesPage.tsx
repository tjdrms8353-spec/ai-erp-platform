import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router-dom'

import { ApiError } from '@/api/errors'
import { createWorkspace, listWorkspaces, type WorkspaceType } from '@/api/workspaces'
import { useAuthStore } from '@/stores/useAuthStore'
import { useWorkspaceStore } from '@/stores/useWorkspaceStore'

const inputCls =
  'w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500'
const labelCls = 'mb-1 block text-sm font-medium text-slate-700'

const TYPE_LABELS: Record<WorkspaceType, string> = {
  PERSONAL: '개인',
  SOLE_PROPRIETOR: '개인사업자',
  COMPANY: '기업',
}

/** 워크스페이스 선택/전환 + 생성 화면. */
export function WorkspacesPage() {
  const { accessToken } = useAuthStore()
  if (!accessToken) return <Navigate to="/" replace />
  return <WorkspacesInner token={accessToken} />
}

function WorkspacesInner({ token }: { token: string }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { currentWorkspaceId, setCurrentWorkspace } = useWorkspaceStore()

  const { data: workspaces, isLoading, error } = useQuery({
    queryKey: ['workspaces'],
    queryFn: () => listWorkspaces(token),
  })

  const [showCreate, setShowCreate] = useState(false)

  return (
    <div className="min-h-screen bg-slate-50 p-8">
      <div className="mx-auto max-w-2xl">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-semibold text-slate-800">워크스페이스</h1>
            <p className="mt-1 text-sm text-slate-500">사용할 워크스페이스를 선택하거나 새로 만드세요.</p>
          </div>
          <Link to="/" className="text-sm text-slate-500 hover:underline">내 계정</Link>
        </div>

        {error instanceof ApiError && (
          <p className="mt-4 rounded-lg bg-red-50 p-3 text-sm text-red-600">{error.message}</p>
        )}

        <div className="mt-6 space-y-3">
          {isLoading && <p className="text-sm text-slate-500">불러오는 중...</p>}
          {workspaces?.map((ws) => (
            <div
              key={ws.id}
              className={`flex items-center justify-between rounded-xl border bg-white p-4 shadow-sm ${
                currentWorkspaceId === ws.id ? 'border-blue-500 ring-1 ring-blue-500' : ''
              }`}
            >
              <div>
                <p className="font-medium text-slate-800">
                  {ws.name}
                  {currentWorkspaceId === ws.id && (
                    <span className="ml-2 rounded bg-blue-100 px-1.5 py-0.5 text-xs text-blue-700">현재</span>
                  )}
                </p>
                <p className="mt-0.5 text-xs text-slate-500">
                  {TYPE_LABELS[ws.type]} · 내 역할 {ws.role} · 멤버 {ws.member_count}명
                  {ws.industry ? ` · ${ws.industry}` : ''}
                </p>
              </div>
              <div className="flex gap-2">
                <button
                  type="button"
                  onClick={() => {
                    // 이전 워크스페이스 데이터가 남지 않도록 캐시 제거 후 전환
                    queryClient.removeQueries()
                    setCurrentWorkspace(ws.id)
                    navigate('/app')
                  }}
                  className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
                >
                  선택
                </button>
                <button
                  type="button"
                  onClick={() => navigate(`/workspaces/${ws.id}`)}
                  className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
                >
                  설정
                </button>
              </div>
            </div>
          ))}
        </div>

        <button
          type="button"
          onClick={() => setShowCreate((v) => !v)}
          className="mt-6 w-full rounded-lg border border-dashed border-slate-300 py-2.5 text-sm text-slate-600 hover:bg-white"
        >
          {showCreate ? '생성 취소' : '+ 새 워크스페이스 만들기'}
        </button>

        {showCreate && (
          <CreateForm
            token={token}
            onDone={() => {
              setShowCreate(false)
              queryClient.invalidateQueries({ queryKey: ['workspaces'] })
            }}
          />
        )}
      </div>
    </div>
  )
}

function CreateForm({ token, onDone }: { token: string; onDone: () => void }) {
  const [name, setName] = useState('')
  const [type, setType] = useState<WorkspaceType>('COMPANY')
  const [industry, setIndustry] = useState('')
  const [purpose, setPurpose] = useState('')

  const mut = useMutation({
    mutationFn: () =>
      createWorkspace(token, {
        name,
        type,
        industry: industry || undefined,
        purpose: purpose || undefined,
      }),
    onSuccess: onDone,
  })

  return (
    <form
      className="mt-4 space-y-4 rounded-xl border bg-white p-5 shadow-sm"
      onSubmit={(e) => {
        e.preventDefault()
        mut.mutate()
      }}
    >
      <div>
        <label className={labelCls} htmlFor="ws-name">워크스페이스 이름</label>
        <input id="ws-name" required className={inputCls} value={name} onChange={(e) => setName(e.target.value)} />
      </div>
      <div>
        <label className={labelCls} htmlFor="ws-type">유형</label>
        <select id="ws-type" className={inputCls} value={type} onChange={(e) => setType(e.target.value as WorkspaceType)}>
          <option value="COMPANY">기업</option>
          <option value="SOLE_PROPRIETOR">개인사업자</option>
          <option value="PERSONAL">개인</option>
        </select>
      </div>
      <div>
        <label className={labelCls} htmlFor="ws-industry">업종 (선택)</label>
        <input id="ws-industry" className={inputCls} value={industry} onChange={(e) => setIndustry(e.target.value)} />
      </div>
      <div>
        <label className={labelCls} htmlFor="ws-purpose">사용 목적 (선택)</label>
        <input id="ws-purpose" className={inputCls} value={purpose} onChange={(e) => setPurpose(e.target.value)} />
      </div>
      {mut.isError && (
        <p className="rounded-lg bg-red-50 p-3 text-sm text-red-600">
          {mut.error instanceof ApiError ? mut.error.message : '생성에 실패했습니다'}
        </p>
      )}
      <button
        type="submit"
        disabled={mut.isPending}
        className="w-full rounded-lg bg-blue-600 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
      >
        {mut.isPending ? '생성 중...' : '워크스페이스 생성'}
      </button>
    </form>
  )
}
