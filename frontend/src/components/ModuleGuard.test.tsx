/** ModuleGuard — 비활성 모듈 접근 차단. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { MockServer } from '@/test/mock-server'
import { useAuthStore } from '@/stores/useAuthStore'
import { useWorkspaceStore } from '@/stores/useWorkspaceStore'
import { ModuleGuard } from './ModuleGuard'

const server = new MockServer()

function renderGuard(module: string | undefined) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <ModuleGuard module={module}>
        <div>보호된 본문</div>
      </ModuleGuard>
    </QueryClientProvider>,
  )
}

function stubModules(enabled: string[]) {
  server.on(/\/workspaces\/\d+\/modules/, 'GET', 200, [
    'accounts', 'transactions', 'schedules', 'todos', 'documents',
  ].map((code) => ({ module_code: code, label: code, enabled: enabled.includes(code), config: {} })))
}

describe('ModuleGuard', () => {
  beforeEach(() => {
    server.install()
    localStorage.clear()
    useAuthStore.setState({ accessToken: 'at', refreshToken: 'rt', user: null })
    useWorkspaceStore.setState({ currentWorkspaceId: 1 })
  })
  afterEach(() => server.restore())

  it('모듈 미지정 시 항상 통과한다', () => {
    renderGuard(undefined)
    expect(screen.getByText('보호된 본문')).toBeInTheDocument()
  })

  it('활성 모듈은 본문을 보여준다', async () => {
    stubModules(['accounts'])
    renderGuard('accounts')
    expect(await screen.findByText('보호된 본문')).toBeInTheDocument()
  })

  it('비활성 모듈은 접근 차단 화면을 보여준다', async () => {
    stubModules(['accounts']) // schedules 비활성
    renderGuard('schedules')
    expect(await screen.findByText('접근 권한 없음')).toBeInTheDocument()
    expect(screen.getByText(/비활성화된 모듈입니다/)).toBeInTheDocument()
    expect(screen.queryByText('보호된 본문')).not.toBeInTheDocument()
  })

  it('모듈 목록에 없는 모듈도 차단된다', async () => {
    stubModules(['accounts'])
    renderGuard('expenses')
    expect(await screen.findByText('접근 권한 없음')).toBeInTheDocument()
  })
})
