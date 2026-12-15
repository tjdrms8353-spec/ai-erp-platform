/** 공통 앱 레이아웃 — 헤더(워크스페이스 전환·사용자) + 사이드바(동적 메뉴) + 본문. */
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useMemo, useState } from 'react'
import { Link, NavLink, Navigate, Outlet, useLocation, useNavigate } from 'react-router-dom'

import { getMe, logout } from '@/api/auth'
import { listNotifications, markAllNotificationsRead, markNotificationRead } from '@/api/notifications'
import { listModules, listWorkspaces } from '@/api/workspaces'
import { menusForType, ROLE_LABELS, TYPE_LABELS, visibleMenus } from '@/lib/menus'
import { useAuthStore } from '@/stores/useAuthStore'
import { useWorkspaceStore } from '@/stores/useWorkspaceStore'
import { Spinner, ToastHost } from './ui'

const WS_TYPE_BADGE: Record<string, string> = {
  PERSONAL: 'bg-violet-50 text-violet-700',
  SOLE_PROPRIETOR: 'bg-teal-50 text-teal-700',
  COMPANY: 'bg-blue-50 text-blue-700',
}

/** 인증·워크스페이스 선택이 필요한 영역의 최상위 레이아웃. */
export function AppLayout() {
  const { accessToken, user } = useAuthStore()
  const { currentWorkspaceId } = useWorkspaceStore()

  if (!accessToken) return <Navigate to="/login" replace />
  if (!user) return <UserLoader />

  // 로그인했지만 워크스페이스가 하나도 없으면 생성/선택 화면으로
  if (user.workspaces.length === 0) return <Navigate to="/workspaces" replace />
  // 활성 워크스페이스 미지정 시 첫 번째로 이동(WorkspaceResolver에서 처리)
  if (!currentWorkspaceId) return <WorkspaceResolver />

  return <Shell />
}

/** 저장된 워크스페이스가 없거나 현재 목록에 없으면 첫 번째 워크스페이스로 정규화. */
function WorkspaceResolver() {
  const { user } = useAuthStore()
  const { setCurrentWorkspace } = useWorkspaceStore()
  const first = user!.workspaces[0]
  useEffect(() => setCurrentWorkspace(first.id), [first.id, setCurrentWorkspace])
  return null
}

function UserLoader() {
  // accessToken만 있고 user가 없는 경우(예: persist 복원) — /auth/me로 복구, 실패 시 로그아웃
  const { accessToken, setUser, clear } = useAuthStore()
  useQuery({
    queryKey: ['me', 'restore'],
    queryFn: async () => {
      try {
        const me = await getMe(accessToken!)
        setUser(me)
        return me
      } catch {
        clear()
        throw new Error('unauthorized')
      }
    },
    retry: false,
  })
  return <Spinner />
}

function Shell() {
  const { user, accessToken, clear } = useAuthStore()
  const { currentWorkspaceId, setCurrentWorkspace } = useWorkspaceStore()
  const [sidebarOpen, setSidebarOpen] = useState(window.innerWidth >= 768)
  const [wsMenuOpen, setWsMenuOpen] = useState(false)
  const [userMenuOpen, setUserMenuOpen] = useState(false)
  const [notifOpen, setNotifOpen] = useState(false)
  const navigate = useNavigate()
  const location = useLocation()
  const queryClient = useQueryClient()

  const { data: workspaces } = useQuery({
    queryKey: ['workspaces', 'list', user!.id],
    queryFn: () => listWorkspaces(accessToken!),
  })

  // 최신 API 목록 우선 — 직접 생성한 새 워크스페이스는 user.workspaces(로그인 시점 스냅샷)에 없을 수 있다
  const current = useMemo(
    () =>
      workspaces?.find((w) => w.id === currentWorkspaceId) ??
      user!.workspaces.find((w) => w.id === currentWorkspaceId) ??
      null,
    [workspaces, user, currentWorkspaceId],
  )

  const { data: modules } = useQuery({
    queryKey: ['workspaces', currentWorkspaceId, 'modules'],
    queryFn: () => listModules(accessToken!, currentWorkspaceId!),
    enabled: !!currentWorkspaceId,
  })

  const enabledCodes = useMemo(
    () => (modules ?? []).filter((m) => m.enabled).map((m) => m.module_code),
    [modules],
  )
  const menus = useMemo(
    () => (current ? visibleMenus(menusForType(current.type), enabledCodes) : []),
    [current, enabledCodes],
  )

  const switchWorkspace = (id: number) => {
    if (id === currentWorkspaceId) return setWsMenuOpen(false)
    // 이전 워크스페이스 데이터가 화면에 남지 않도록 전체 쿼리 캐시 제거 후 전환
    queryClient.removeQueries()
    setCurrentWorkspace(id)
    setWsMenuOpen(false)
    navigate('/app')
  }

  const doLogout = async () => {
    try { await logout(accessToken!) } catch { /* 이미 만료돼도 로컬 정리 */ }
    queryClient.clear()
    clear()
    setCurrentWorkspace(null)
    navigate('/')
  }

  if (!current) return null
  const canWrite = current.role !== 'viewer'

  return (
    <div className="flex min-h-screen bg-slate-50">
      {/* 사이드바 */}
      <aside
        id="app-sidebar"
        aria-label="주 메뉴"
        className={`fixed inset-y-0 left-0 z-40 w-56 border-r border-slate-200 bg-white transition-transform md:static md:translate-x-0 ${
          sidebarOpen ? 'translate-x-0' : '-translate-x-full'
        }`}
      >
        <div className="flex h-14 items-center border-b border-slate-100 px-4">
          <span className="text-base font-bold text-slate-800">AI ERP</span>
        </div>
        <nav className="flex flex-col gap-0.5 p-3">
          {menus.map((m) => (
            <NavLink
              key={m.path}
              to={m.path}
              end={m.path === '/app'}
              className={({ isActive }) =>
                `flex items-center justify-between rounded-lg px-3 py-2 text-sm ${
                  isActive ? 'bg-blue-50 font-medium text-blue-700' : 'text-slate-600 hover:bg-slate-50'
                }`
              }
              onClick={() => window.innerWidth < 768 && setSidebarOpen(false)}
            >
              <span>{m.label}</span>
              {m.upcoming && <span className="text-[10px] text-slate-400">준비 중</span>}
            </NavLink>
          ))}
          <NavLink
            to="/guide"
            className="mt-2 flex items-center rounded-lg border-t border-slate-100 px-3 py-2 pt-3 text-sm text-slate-500 hover:bg-slate-50 hover:text-blue-600"
          >
            사용 가이드
          </NavLink>
        </nav>
      </aside>
      {/* 모바일 오버레이 */}
      {sidebarOpen && (
        <div className="fixed inset-0 z-30 bg-black/30 md:hidden" onClick={() => setSidebarOpen(false)} />
      )}

      <div className="flex min-w-0 flex-1 flex-col">
        {/* 헤더 */}
        <header className="sticky top-0 z-20 flex h-14 items-center gap-3 border-b border-slate-200 bg-white px-4">
          <button
            type="button"
            className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 md:hidden"
            onClick={() => setSidebarOpen(!sidebarOpen)}
            aria-label="메뉴"
            aria-controls="app-sidebar"
            aria-expanded={sidebarOpen}
          >
            ☰
          </button>

          {/* 워크스페이스 전환 */}
          <div className="relative min-w-0">
            <button
              type="button"
              className="flex min-w-0 items-center gap-2 rounded-lg border border-slate-200 px-3 py-1.5 text-sm hover:bg-slate-50"
              onClick={() => setWsMenuOpen(!wsMenuOpen)}
            >
              <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${WS_TYPE_BADGE[current.type]}`}>
                {TYPE_LABELS[current.type]}
              </span>
              <span className="max-w-20 truncate font-medium text-slate-800 sm:max-w-40">{current.name}</span>
              <span className="hidden text-xs text-slate-400 sm:inline">{ROLE_LABELS[current.role]}</span>
              <span className="text-slate-400">▾</span>
            </button>
            {wsMenuOpen && (
              <div className="absolute left-0 top-full z-50 mt-1 w-72 rounded-xl border border-slate-200 bg-white p-1.5 shadow-lg">
                {(workspaces ?? user!.workspaces).map((w) => (
                  <button
                    key={w.id}
                    type="button"
                    className={`flex w-full items-center gap-2 rounded-lg px-3 py-2 text-left text-sm hover:bg-slate-50 ${
                      w.id === currentWorkspaceId ? 'bg-blue-50' : ''
                    }`}
                    onClick={() => switchWorkspace(w.id)}
                  >
                    <span className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${WS_TYPE_BADGE[w.type]}`}>
                      {TYPE_LABELS[w.type]}
                    </span>
                    <span className="flex-1 truncate text-slate-800">{w.name}</span>
                    {w.id === currentWorkspaceId && <span className="text-blue-600">✓</span>}
                  </button>
                ))}
                <Link
                  to="/workspaces"
                  className="mt-1 block rounded-lg border-t border-slate-100 px-3 py-2 text-center text-xs text-blue-600 hover:bg-slate-50"
                  onClick={() => setWsMenuOpen(false)}
                >
                  + 새 워크스페이스 만들기
                </Link>
              </div>
            )}
          </div>

          <div className="flex-1" />
          {/* 내부 알림 */}
          <NotificationBell open={notifOpen} setOpen={setNotifOpen} />

          {/* 사용자 메뉴 */}
          <div className="relative">
            <button
              type="button"
              aria-label="사용자 메뉴"
              className="flex h-8 w-8 items-center justify-center rounded-full bg-slate-200 text-sm font-semibold text-slate-600"
              onClick={() => setUserMenuOpen(!userMenuOpen)}
            >
              {user!.display_name.slice(0, 1)}
            </button>
            {userMenuOpen && (
              <div className="absolute right-0 top-full z-50 mt-1 w-52 rounded-xl border border-slate-200 bg-white p-1.5 shadow-lg">
                <div className="border-b border-slate-100 px-3 py-2">
                  <p className="truncate text-sm font-medium text-slate-800">{user!.display_name}</p>
                  <p className="truncate text-xs text-slate-400">{user!.email}</p>
                </div>
                <Link to="/app/settings" className="block rounded-lg px-3 py-2 text-sm text-slate-600 hover:bg-slate-50" onClick={() => setUserMenuOpen(false)}>
                  설정
                </Link>
                <button type="button" className="w-full rounded-lg px-3 py-2 text-left text-sm text-red-600 hover:bg-red-50" onClick={doLogout}>
                  로그아웃
                </button>
              </div>
            )}
          </div>
        </header>

        {/* 본문 */}
        <main className="flex-1 p-4 md:p-6" key={location.pathname + String(currentWorkspaceId)}>
          {user!.is_demo && <DemoBanner />}
          <Outlet context={{ canWrite, role: current.role }} />
        </main>
      </div>
      <ToastHost />
    </div>
  )
}



/** 데모 체험 안내 배너 — 데모 계정일 때만 표시. 종료·가이드·회원가입 연결. */
function DemoBanner() {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { clear } = useAuthStore()
  const { setCurrentWorkspace } = useWorkspaceStore()
  const endDemo = () => {
    queryClient.clear()
    clear()
    setCurrentWorkspace(null)
    navigate('/')
  }
  return (
    <div className="mb-4 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border border-amber-200 bg-amber-50 px-4 py-2.5 text-sm" role="status">
      <span className="font-medium text-amber-800">데모 체험 중 — 가상 샘플 데이터입니다</span>
      <span className="text-xs text-amber-700">24시간 후 만료 · 파일 5개 · AI 30회 제한</span>
      <span className="flex-1" />
      <Link to="/guide" className="text-xs font-medium text-blue-600 hover:underline">사용 가이드</Link>
      <Link to="/login?mode=register" className="text-xs font-medium text-blue-600 hover:underline">회원가입</Link>
      <button type="button" onClick={endDemo} className="text-xs font-medium text-slate-500 hover:text-slate-700">데모 종료</button>
    </div>
  )
}


function NotificationBell({ open, setOpen }: { open: boolean; setOpen: (v: boolean) => void }) {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  const query = useQuery({ queryKey: ['notifications'], queryFn: () => listNotifications(20), refetchInterval: 60_000 })
  const unread = query.data?.unread_count ?? 0
  const refresh = () => queryClient.invalidateQueries({ queryKey: ['notifications'] })
  const readOne = async (id: number, link: string | null) => {
    await markNotificationRead(id)
    await refresh()
    if (link) navigate(link)
  }
  const readAll = async () => {
    await markAllNotificationsRead()
    await refresh()
  }
  return (
    <div className="relative">
      <button type="button" aria-label="알림" className="relative rounded-lg px-2 py-1 text-lg hover:bg-slate-100" onClick={() => setOpen(!open)}>
        🔔
        {unread > 0 && <span className="absolute -right-1 -top-1 rounded-full bg-red-500 px-1.5 text-[10px] font-semibold text-white">{unread > 99 ? '99+' : unread}</span>}
      </button>
      {open && (
        <div className="absolute right-0 top-full z-50 mt-1 w-80 rounded-xl border border-slate-200 bg-white shadow-lg">
          <div className="flex items-center justify-between border-b border-slate-100 px-3 py-2">
            <span className="text-sm font-semibold text-slate-700">알림</span>
            <button type="button" className="text-xs text-blue-600 hover:underline" onClick={readAll}>모두 읽음</button>
          </div>
          <div className="max-h-96 overflow-y-auto p-1.5">
            {query.isLoading && <div className="p-4"><Spinner /></div>}
            {query.data?.items.length === 0 && <p className="p-4 text-center text-sm text-slate-400">알림이 없습니다</p>}
            {query.data?.items.map((n) => (
              <button key={n.id} type="button" onClick={() => readOne(n.id, n.link)} className={`w-full rounded-lg px-3 py-2 text-left hover:bg-slate-50 ${n.read_at ? 'opacity-60' : 'bg-blue-50/50'}`}>
                <div className="text-sm font-medium text-slate-800">{n.title}</div>
                {n.body && <div className="mt-0.5 text-xs text-slate-500">{n.body}</div>}
                <div className="mt-1 text-[11px] text-slate-400">{n.created_at ? new Date(n.created_at).toLocaleString('ko-KR') : ''}</div>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
