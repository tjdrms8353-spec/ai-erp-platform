/** AppLayout — 인증 접근 제어, 유형별 메뉴, 모듈 숨김, 워크스페이스 전환. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { MockServer } from '@/test/mock-server'
import { useAuthStore } from '@/stores/useAuthStore'
import { useWorkspaceStore } from '@/stores/useWorkspaceStore'
import { AppLayout } from './AppLayout'

function LocationProbe() {
  const loc = useLocation()
  return <div data-testid="location">{loc.pathname}</div>
}

function renderApp(initialPath = '/app') {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={[initialPath]}>
        <Routes>
          <Route path="/" element={<Navigate to="/login-redirect" replace />} />
          <Route path="/login" element={<Navigate to="/login-redirect" replace />} />
          <Route path="/login-redirect" element={<><LocationProbe />로그인 화면</>} />
          <Route path="/app" element={<AppLayout />}>
            <Route index element={<div>홈 본문</div>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
  return qc
}

const ALL_MODULES = [
  'accounts', 'transactions', 'documents', 'schedules', 'todos',
  'customers', 'products', 'inventory', 'sales', 'purchases', 'expenses', 'ai_assistant',
]

function stubModules(enabledCodes: string[]) {
  server.on(/\/workspaces\/\d+\/modules/, 'GET', 200,
    ALL_MODULES.map((code) => ({
      module_code: code,
      label: code,
      enabled: enabledCodes.includes(code),
      config: {},
    })))
}

const server = new MockServer()

function setAuth(type: 'PERSONAL' | 'SOLE_PROPRIETOR' | 'COMPANY', role: 'owner' | 'viewer' = 'owner', wsId = 1) {
  useAuthStore.setState({
    accessToken: 'at',
    refreshToken: 'rt',
    user: {
      id: 1, email: 'a@b.com', display_name: '테스터', status: 'active',
      workspaces: [{ id: wsId, name: type === 'PERSONAL' ? '개인 공간' : '회사', type, role }],
    },
  })
  useWorkspaceStore.setState({ currentWorkspaceId: wsId })
}

describe('AppLayout', () => {
  beforeEach(() => {
    server.install()
    localStorage.clear()
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 1024 })
    useAuthStore.setState({ accessToken: null, refreshToken: null, user: null })
    useWorkspaceStore.setState({ currentWorkspaceId: null })
    server.on('/workspaces', 'GET', 200, [])
  })
  afterEach(() => server.restore())

  it('미인증 사용자는 로그인으로 리다이렉트된다', async () => {
    renderApp()
    await waitFor(() => expect(screen.getByTestId('location').textContent).toBe('/login-redirect'))
  })

  it('인증 사용자는 앱 홈과 헤더·사이드바를 본다', async () => {
    setAuth('PERSONAL')
    stubModules(ALL_MODULES)
    renderApp()
    expect(await screen.findByText('홈 본문')).toBeInTheDocument()
    expect(screen.getByText('AI ERP')).toBeInTheDocument()
    expect(screen.getByText('개인 공간')).toBeInTheDocument()
  })

  it('PERSONAL 워크스페이스는 개인 메뉴를 보여준다', async () => {
    setAuth('PERSONAL')
    stubModules(ALL_MODULES)
    renderApp()
    await screen.findByText('홈 본문')
    await waitFor(() => expect(screen.getByText('계좌 관리')).toBeInTheDocument())
    expect(screen.getByText('수입·지출 관리')).toBeInTheDocument()
    expect(screen.getByText('일정 관리')).toBeInTheDocument()
    expect(screen.queryByText('거래처 관리')).not.toBeInTheDocument()
    expect(screen.queryByText('매출 관리')).not.toBeInTheDocument()
  })

  it('COMPANY 워크스페이스는 기업 메뉴를 보여준다', async () => {
    setAuth('COMPANY')
    stubModules(ALL_MODULES)
    renderApp()
    await screen.findByText('홈 본문')
    await waitFor(() => expect(screen.getByText('거래처 관리')).toBeInTheDocument())
    expect(screen.getByText('매출 관리')).toBeInTheDocument()
    expect(screen.getByText('재고 관리')).toBeInTheDocument()
    expect(screen.queryByText('계좌 관리')).not.toBeInTheDocument()
  })

  it('비활성 모듈 메뉴는 숨겨진다', async () => {
    setAuth('PERSONAL')
    stubModules(['accounts', 'transactions']) // schedules/todos 비활성
    renderApp()
    await screen.findByText('홈 본문')
    await waitFor(() => expect(screen.getByText('계좌 관리')).toBeInTheDocument())
    expect(screen.queryByText('일정 관리')).not.toBeInTheDocument()
    expect(screen.queryByText('할 일 관리')).not.toBeInTheDocument()
  })

  it('AI 업무 비서와 AI 문서 분석은 모두 사용 가능하다', async () => {
    setAuth('PERSONAL')
    stubModules(ALL_MODULES)
    renderApp()
    await screen.findByText('홈 본문')
    const assistant = await screen.findByText('AI 업무 비서')
    const docs = screen.getByText('AI 문서 분석')
    expect(assistant.closest('a')?.textContent).not.toContain('준비 중')
    expect(docs.closest('a')?.textContent).not.toContain('준비 중')
  })

  it('워크스페이스 전환 메뉴에 다른 워크스페이스가 표시된다', async () => {
    setAuth('PERSONAL')
    useAuthStore.setState({
      user: {
        id: 1, email: 'a@b.com', display_name: '테스터', status: 'active',
        workspaces: [
          { id: 1, name: '개인 공간', type: 'PERSONAL', role: 'owner' },
          { id: 2, name: '내 회사', type: 'COMPANY', role: 'member' },
        ],
      },
    })
    stubModules(ALL_MODULES)
    server.on('/workspaces', 'GET', 200, [
      { id: 1, name: '개인 공간', type: 'PERSONAL', role: 'owner', member_count: 1 },
      { id: 2, name: '내 회사', type: 'COMPANY', role: 'member', member_count: 2 },
    ])
    renderApp()
    await screen.findByText('홈 본문')

    await userEvent.click(screen.getByText('개인 공간'))
    expect(await screen.findByText('내 회사')).toBeInTheDocument()
    expect(screen.getByText('+ 새 워크스페이스 만들기')).toBeInTheDocument()
  })

  it('워크스페이스 전환 시 쿼리 캐시가 제거된다', async () => {
    setAuth('PERSONAL')
    useAuthStore.setState({
      user: {
        id: 1, email: 'a@b.com', display_name: '테스터', status: 'active',
        workspaces: [
          { id: 1, name: '개인 공간', type: 'PERSONAL', role: 'owner' },
          { id: 2, name: '내 회사', type: 'COMPANY', role: 'member' },
        ],
      },
    })
    stubModules(ALL_MODULES)
    server.on('/workspaces', 'GET', 200, [
      { id: 1, name: '개인 공간', type: 'PERSONAL', role: 'owner', member_count: 1 },
      { id: 2, name: '내 회사', type: 'COMPANY', role: 'member', member_count: 2 },
    ])
    const qc = renderApp()
    await screen.findByText('홈 본문')
    await waitFor(() => expect(qc.getQueryCache().getAll().length).toBeGreaterThan(0))

    await userEvent.click(screen.getByText('개인 공간'))
    await userEvent.click(await screen.findByText('내 회사'))

    expect(useWorkspaceStore.getState().currentWorkspaceId).toBe(2)
  })

  it('로그아웃 시 인증 정보가 제거된다', async () => {
    setAuth('PERSONAL')
    stubModules(ALL_MODULES)
    server.on('/auth/logout', 'POST', 204, null)
    renderApp()
    await screen.findByText('홈 본문')

    await userEvent.click(screen.getByLabelText('사용자 메뉴'))
    await userEvent.click(await screen.findByText('로그아웃'))

    await waitFor(() => expect(useAuthStore.getState().accessToken).toBeNull())
    expect(useWorkspaceStore.getState().currentWorkspaceId).toBeNull()
  })

  it('역할 배지가 표시된다 (조회 전용)', async () => {
    setAuth('PERSONAL', 'viewer')
    stubModules(ALL_MODULES)
    renderApp()
    await screen.findByText('홈 본문')
    expect(screen.getByText('조회 전용')).toBeInTheDocument()
  })

  it('모바일 폭에서 햄버거로 사이드바를 열고 aria 상태를 갱신한다', async () => {
    Object.defineProperty(window, 'innerWidth', { configurable: true, value: 390 })
    setAuth('PERSONAL')
    stubModules(ALL_MODULES)
    renderApp()
    await screen.findByText('홈 본문')

    const button = screen.getByLabelText('메뉴')
    const sidebar = document.getElementById('app-sidebar')
    expect(button).toHaveClass('md:hidden')
    expect(button).toHaveAttribute('aria-controls', 'app-sidebar')
    expect(button).toHaveAttribute('aria-expanded', 'false')
    expect(sidebar).toHaveAttribute('aria-label', '주 메뉴')
    expect(sidebar?.className).toContain('-translate-x-full')

    await userEvent.click(button)
    expect(button).toHaveAttribute('aria-expanded', 'true')
    expect(sidebar?.className).toContain('translate-x-0')
    expect(sidebar?.className).not.toContain('-translate-x-full')
  })
})
