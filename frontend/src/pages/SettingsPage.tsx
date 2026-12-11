/** /app/settings — 내 정보·현재 워크스페이스·비밀번호 변경. 워크스페이스 상세 설정은 /workspaces/:id로 이동. */
import { useMutation } from '@tanstack/react-query'
import { useState } from 'react'
import { Link } from 'react-router-dom'

import { changePassword } from '@/api/auth'
import { Card, ErrorState, PageHeader } from '@/components/ui'
import { ROLE_LABELS, TYPE_LABELS } from '@/lib/menus'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'
import { useAuthStore } from '@/stores/useAuthStore'

const inputCls =
  'w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500'

export function SettingsPage() {
  const { user } = useAuthStore()
  const { current: ws } = useCurrentWorkspace()

  return (
    <>
      <PageHeader title="설정" description="내 계정 정보와 워크스페이스 설정을 관리합니다." />
      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <h3 className="mb-3 text-sm font-semibold text-slate-800">내 계정</h3>
          <dl className="space-y-2 text-sm">
            <div className="flex justify-between"><dt className="text-slate-500">이름</dt><dd className="text-slate-800">{user?.display_name}</dd></div>
            <div className="flex justify-between"><dt className="text-slate-500">이메일</dt><dd className="text-slate-800">{user?.email}</dd></div>
          </dl>
          {ws && (
            <div className="mt-4 border-t border-slate-100 pt-4 text-sm">
              <div className="flex justify-between">
                <span className="text-slate-500">현재 워크스페이스</span>
                <span className="text-slate-800">{ws.name} ({TYPE_LABELS[ws.type]} · {ROLE_LABELS[ws.role]})</span>
              </div>
              <Link
                to={`/workspaces/${ws.id}`}
                className="mt-3 inline-block rounded-lg border border-slate-300 px-3 py-1.5 text-sm text-slate-700 hover:bg-slate-50"
              >
                워크스페이스 설정 (멤버·모듈·초대)
              </Link>
            </div>
          )}
        </Card>
        <PasswordChangeCard />
      </div>
    </>
  )
}

function PasswordChangeCard() {
  const [current, setCurrent] = useState('')
  const [next, setNext] = useState('')
  const [next2, setNext2] = useState('')
  const [done, setDone] = useState(false)

  const mut = useMutation({
    mutationFn: () => changePassword(current, next),
    onSuccess: () => {
      setDone(true)
      setCurrent(''); setNext(''); setNext2('')
    },
  })

  const valid = current.length >= 8 && next.length >= 8 && next === next2

  return (
    <Card>
      <h3 className="mb-3 text-sm font-semibold text-slate-800">비밀번호 변경</h3>
      <form
        className="space-y-3"
        onSubmit={(e) => {
          e.preventDefault()
          if (valid) { setDone(false); mut.mutate() }
        }}
      >
        <div>
          <label className="mb-1 block text-xs text-slate-500" htmlFor="pw-cur">현재 비밀번호</label>
          <input id="pw-cur" type="password" required minLength={8} autoComplete="current-password"
            className={inputCls} value={current} onChange={(e) => setCurrent(e.target.value)} />
        </div>
        <div>
          <label className="mb-1 block text-xs text-slate-500" htmlFor="pw-next">새 비밀번호 (8자 이상)</label>
          <input id="pw-next" type="password" required minLength={8} autoComplete="new-password"
            className={inputCls} value={next} onChange={(e) => setNext(e.target.value)} />
        </div>
        <div>
          <label className="mb-1 block text-xs text-slate-500" htmlFor="pw-next2">새 비밀번호 확인</label>
          <input id="pw-next2" type="password" required minLength={8} autoComplete="new-password"
            className={inputCls} value={next2} onChange={(e) => setNext2(e.target.value)} />
          {next2 && next !== next2 && <p className="mt-1 text-xs text-red-500">비밀번호가 일치하지 않습니다.</p>}
        </div>
        {mut.isError && <ErrorState error={mut.error} />}
        {done && !mut.isPending && <p className="rounded-lg bg-emerald-50 p-2 text-sm text-emerald-700">비밀번호가 변경되었습니다.</p>}
        <button
          type="submit"
          disabled={!valid || mut.isPending}
          className="rounded-lg bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {mut.isPending ? '변경 중...' : '비밀번호 변경'}
        </button>
      </form>
    </Card>
  )
}
