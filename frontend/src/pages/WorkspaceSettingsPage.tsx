import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, Navigate, useParams } from 'react-router-dom'

import { ApiError } from '@/api/errors'
import {
  createInvite,
  listInvites,
  listMembers,
  listModules,
  listWorkspaces,
  revokeInvite,
  updateMember,
  updateModule,
  updateWorkspace,
  type Role,
} from '@/api/workspaces'
import { useAuthStore } from '@/stores/useAuthStore'

const inputCls =
  'w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500'
const labelCls = 'mb-1 block text-sm font-medium text-slate-700'
const sectionCls = 'rounded-xl border bg-white p-5 shadow-sm'
const btnCls = 'rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50 disabled:opacity-50'

/** 워크스페이스 설정 화면 — 기본 정보/멤버/초대/모듈. 변경은 owner만 가능. */
export function WorkspaceSettingsPage() {
  const { accessToken, user } = useAuthStore()
  const { id } = useParams()
  const wsId = Number(id)
  if (!accessToken || !user || Number.isNaN(wsId)) return <Navigate to="/" replace />
  return <SettingsInner token={accessToken} wsId={wsId} />
}

function SettingsInner({ token, wsId }: { token: string; wsId: number }) {
  const queryClient = useQueryClient()
  const wsQuery = useQuery({
    queryKey: ['workspaces'],
    queryFn: () => listWorkspaces(token),
  })
  const ws = wsQuery.data?.find((w) => w.id === wsId)
  const isOwner = ws?.role === 'owner'

  const invalidate = () => {
    queryClient.invalidateQueries({ queryKey: ['workspaces'] })
    queryClient.invalidateQueries({ queryKey: ['members', wsId] })
    queryClient.invalidateQueries({ queryKey: ['invites', wsId] })
    queryClient.invalidateQueries({ queryKey: ['modules', wsId] })
  }

  if (wsQuery.isLoading) return <Shell><p className="text-sm text-slate-500">불러오는 중...</p></Shell>
  if (!ws) {
    return (
      <Shell>
        <p className="text-sm text-red-600">워크스페이스를 찾을 수 없습니다.</p>
      </Shell>
    )
  }

  return (
    <div className="min-h-screen bg-slate-50 p-8">
      <div className="mx-auto max-w-3xl space-y-6">
        <div className="flex items-center justify-between">
          <div>
            <h1 className="text-xl font-semibold text-slate-800">{ws.name}</h1>
            <p className="mt-1 text-sm text-slate-500">
              {ws.type} · 내 역할 {ws.role} · 멤버 {ws.member_count}명
            </p>
          </div>
          <Link to="/workspaces" className="text-sm text-slate-500 hover:underline">← 목록으로</Link>
        </div>

        <InfoSection token={token} wsId={wsId} ws={ws} isOwner={isOwner} onDone={invalidate} />
        <MembersSection token={token} wsId={wsId} isOwner={isOwner} onDone={invalidate} />
        {isOwner && <InvitesSection token={token} wsId={wsId} onDone={invalidate} />}
        <ModulesSection token={token} wsId={wsId} isOwner={isOwner} onDone={invalidate} />
      </div>
    </div>
  )
}

function Shell({ children }: { children: React.ReactNode }) {
  return (
    <div className="min-h-screen bg-slate-50 p-8">
      <div className="mx-auto max-w-3xl">{children}</div>
    </div>
  )
}

function InfoSection({ token, wsId, ws, isOwner, onDone }: {
  token: string; wsId: number; ws: { name: string; industry: string | null; purpose: string | null }
  isOwner: boolean; onDone: () => void
}) {
  const [name, setName] = useState(ws.name)
  const [industry, setIndustry] = useState(ws.industry ?? '')
  const [purpose, setPurpose] = useState(ws.purpose ?? '')

  const mut = useMutation({
    mutationFn: () => updateWorkspace(token, wsId, {
      name, industry: industry || undefined, purpose: purpose || undefined,
    }),
    onSuccess: onDone,
  })

  return (
    <section className={sectionCls}>
      <h2 className="font-medium text-slate-800">기본 정보</h2>
      <form
        className="mt-4 space-y-3"
        onSubmit={(e) => {
          e.preventDefault()
          mut.mutate()
        }}
      >
        <div>
          <label className={labelCls} htmlFor="s-name">이름</label>
          <input id="s-name" className={inputCls} value={name} disabled={!isOwner} onChange={(e) => setName(e.target.value)} />
        </div>
        <div className="grid grid-cols-2 gap-3">
          <div>
            <label className={labelCls} htmlFor="s-industry">업종</label>
            <input id="s-industry" className={inputCls} value={industry} disabled={!isOwner} onChange={(e) => setIndustry(e.target.value)} />
          </div>
          <div>
            <label className={labelCls} htmlFor="s-purpose">사용 목적</label>
            <input id="s-purpose" className={inputCls} value={purpose} disabled={!isOwner} onChange={(e) => setPurpose(e.target.value)} />
          </div>
        </div>
        {mut.isError && (
          <p className="rounded-lg bg-red-50 p-3 text-sm text-red-600">
            {mut.error instanceof ApiError ? mut.error.message : '저장에 실패했습니다'}
          </p>
        )}
        {isOwner && (
          <button type="submit" disabled={mut.isPending} className={btnCls}>
            {mut.isPending ? '저장 중...' : '저장'}
          </button>
        )}
        {!isOwner && <p className="text-xs text-slate-400">워크스페이스 설정은 owner만 변경할 수 있습니다.</p>}
      </form>
    </section>
  )
}

function MembersSection({ token, wsId, isOwner, onDone }: {
  token: string; wsId: number; isOwner: boolean; onDone: () => void
}) {
  const { data: members } = useQuery({
    queryKey: ['members', wsId],
    queryFn: () => listMembers(token, wsId),
  })
  const mut = useMutation({
    mutationFn: ({ userId, req }: { userId: number; req: { role?: Role; remove?: boolean } }) =>
      updateMember(token, wsId, userId, req),
    onSuccess: onDone,
  })

  return (
    <section className={sectionCls}>
      <h2 className="font-medium text-slate-800">멤버</h2>
      <div className="mt-4 space-y-2">
        {members?.map((m) => (
          <div key={m.user_id} className="flex items-center justify-between rounded-lg border p-3 text-sm">
            <div>
              <span className="font-medium text-slate-800">{m.display_name}</span>
              <span className="ml-2 text-slate-500">{m.email}</span>
            </div>
            <div className="flex items-center gap-2">
              {isOwner && m.role !== 'owner' ? (
                <>
                  <select
                    className="rounded-lg border border-slate-300 px-2 py-1 text-sm"
                    value={m.role}
                    onChange={(e) => mut.mutate({ userId: m.user_id, req: { role: e.target.value as Role } })}
                  >
                    <option value="admin">admin</option>
                    <option value="member">member</option>
                    <option value="viewer">viewer</option>
                  </select>
                  <button
                    type="button"
                    onClick={() => mut.mutate({ userId: m.user_id, req: { remove: true } })}
                    className="rounded-lg border border-red-200 px-2 py-1 text-xs text-red-600 hover:bg-red-50"
                  >
                    제거
                  </button>
                </>
              ) : (
                <span className="rounded bg-slate-100 px-2 py-0.5 text-xs text-slate-600">{m.role}</span>
              )}
            </div>
          </div>
        ))}
      </div>
      {mut.isError && (
        <p className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-600">
          {mut.error instanceof ApiError ? mut.error.message : '처리에 실패했습니다'}
        </p>
      )}
    </section>
  )
}

function InvitesSection({ token, wsId, onDone }: {
  token: string; wsId: number; onDone: () => void
}) {
  const [email, setEmail] = useState('')
  const [role, setRole] = useState<Role>('member')
  const { data: invites } = useQuery({
    queryKey: ['invites', wsId],
    queryFn: () => listInvites(token, wsId),
  })

  const createMut = useMutation({
    mutationFn: () => createInvite(token, wsId, email, role),
    onSuccess: () => {
      setEmail('')
      onDone()
    },
  })
  const revokeMut = useMutation({
    mutationFn: (inviteId: number) => revokeInvite(token, inviteId),
    onSuccess: onDone,
  })

  const inviteLink = (token_: string) => `${window.location.origin}/invite/${token_}`

  return (
    <section className={sectionCls}>
      <h2 className="font-medium text-slate-800">직원 초대</h2>
      <form
        className="mt-4 flex gap-2"
        onSubmit={(e) => {
          e.preventDefault()
          createMut.mutate()
        }}
      >
        <input
          type="email" required placeholder="초대할 이메일"
          className={`${inputCls} flex-1`}
          value={email} onChange={(e) => setEmail(e.target.value)}
        />
        <select className="rounded-lg border border-slate-300 px-2 text-sm" value={role} onChange={(e) => setRole(e.target.value as Role)}>
          <option value="admin">admin</option>
          <option value="member">member</option>
          <option value="viewer">viewer</option>
        </select>
        <button type="submit" disabled={createMut.isPending} className={btnCls}>초대 링크 생성</button>
      </form>
      {createMut.isError && (
        <p className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-600">
          {createMut.error instanceof ApiError ? createMut.error.message : '초대 생성에 실패했습니다'}
        </p>
      )}
      <div className="mt-4 space-y-2">
        {invites?.map((i) => (
          <div key={i.id} className="rounded-lg border p-3 text-sm">
            <div className="flex items-center justify-between">
              <span className="text-slate-800">{i.email} <span className="text-xs text-slate-500">({i.role})</span></span>
              <div className="flex items-center gap-2">
                <span className="text-xs text-slate-500">{i.status} · 만료 {new Date(i.expires_at).toLocaleDateString()}</span>
                {i.status === 'pending' && (
                  <button type="button" onClick={() => revokeMut.mutate(i.id)} className="text-xs text-red-600 hover:underline">
                    취소
                  </button>
                )}
              </div>
            </div>
            {i.status === 'pending' && (
              <p className="mt-1 select-all break-all rounded bg-slate-50 px-2 py-1 text-xs text-slate-500">
                {inviteLink(i.token)}
              </p>
            )}
          </div>
        ))}
        {invites?.length === 0 && <p className="text-sm text-slate-400">발송된 초대가 없습니다.</p>}
      </div>
    </section>
  )
}

function ModulesSection({ token, wsId, isOwner, onDone }: {
  token: string; wsId: number; isOwner: boolean; onDone: () => void
}) {
  const { data: modules } = useQuery({
    queryKey: ['modules', wsId],
    queryFn: () => listModules(token, wsId),
  })
  const mut = useMutation({
    mutationFn: ({ code, enabled }: { code: string; enabled: boolean }) =>
      updateModule(token, wsId, code, enabled),
    onSuccess: onDone,
  })

  return (
    <section className={sectionCls}>
      <h2 className="font-medium text-slate-800">모듈</h2>
      <p className="mt-1 text-xs text-slate-500">활성화된 모듈이 메뉴에 표시됩니다.</p>
      <div className="mt-4 grid grid-cols-2 gap-2">
        {modules?.map((m) => (
          <label
            key={m.module_code}
            className={`flex items-center justify-between rounded-lg border p-3 text-sm ${isOwner ? 'cursor-pointer hover:bg-slate-50' : ''}`}
          >
            <span className="text-slate-800">{m.label} <span className="text-xs text-slate-400">({m.module_code})</span></span>
            <input
              type="checkbox"
              checked={m.enabled}
              disabled={!isOwner || mut.isPending}
              onChange={(e) => mut.mutate({ code: m.module_code, enabled: e.target.checked })}
              className="h-4 w-4 accent-blue-600"
            />
          </label>
        ))}
      </div>
      {mut.isError && (
        <p className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-600">
          {mut.error instanceof ApiError ? mut.error.message : '변경에 실패했습니다'}
        </p>
      )}
    </section>
  )
}
