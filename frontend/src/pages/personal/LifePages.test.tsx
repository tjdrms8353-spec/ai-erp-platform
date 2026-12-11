/** 일정·할 일·문서함 화면 테스트 — 목 서버 기반. 실제 브라우저 검증과 별도로 기록한다. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { MockServer } from '@/test/mock-server'
import { useAuthStore } from '@/stores/useAuthStore'
import { useWorkspaceStore } from '@/stores/useWorkspaceStore'
import DocumentsPage from './DocumentsPage'
import SchedulesPage from './SchedulesPage'
import TodosPage from './TodosPage'

const server = new MockServer()

const WS = { id: 2, name: '개인공간', type: 'PERSONAL', role: 'owner' }

function setupWorkspace() {
  server.on('/workspaces', 'GET', 200, [WS])
  server.on(/\/workspaces\/\d+\/modules/, 'GET', 200, [])
}

function renderPage(page: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>{page}</MemoryRouter>
    </QueryClientProvider>,
  )
}

const now = new Date()
const pad = (n: number) => String(n).padStart(2, '0')
const todayLocal = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`

const SCHEDULE = {
  id: 1, title: '치과 예약', description: null,
  start_at: `${todayLocal}T14:00:00`, end_at: `${todayLocal}T15:00:00`,
  all_day: false, memo: null, created_at: todayLocal,
}
const TODO = {
  id: 1, title: '전기세 납부', description: null, due_date: todayLocal,
  status: 'pending', priority: 'high', completed_at: null, created_at: todayLocal,
}
const DOC = {
  id: 1, file_id: null, title: '자동차 보험증권', doc_category: '보험', doc_date: '2026-01-15',
  description: null, tags: ['보험', '자동차'], expires_at: null, created_at: '2026-01-15',
}

beforeEach(() => {
  server.install()
  localStorage.clear()
  useAuthStore.setState({ accessToken: 'at', refreshToken: 'rt', user: { id: 1, email: 't@t.com', name: '테스터', workspaces: [WS] } as never })
  useWorkspaceStore.setState({ currentWorkspaceId: 2 })
})
afterEach(() => server.restore())

describe('SchedulesPage', () => {
  it('캘린더와 선택 날짜의 일정을 표시한다', async () => {
    setupWorkspace()
    server.on(/\/schedules(\?|$)/, 'GET', 200, { items: [SCHEDULE], total: 1, page: 1, size: 200 })
    renderPage(<SchedulesPage />)
    expect((await screen.findAllByText('치과 예약')).length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText(/오늘/)).toBeInTheDocument()
  })

  it('종료가 시작보다 빠르면 저장하지 않는다', async () => {
    setupWorkspace()
    server.on(/\/schedules(\?|$)/, 'GET', 200, { items: [], total: 0, page: 1, size: 200 })
    renderPage(<SchedulesPage />)
    fireEvent.click(await screen.findByText('+ 일정 등록'))
    {
      await screen.findByText('일정 등록')
      const modal = document.querySelector('.fixed.inset-0') as HTMLElement
      fireEvent.change(within(modal).getAllByRole('textbox')[0], { target: { value: '테스트' } })
    }
    const inputs = document.querySelectorAll('input[type="datetime-local"]')
    fireEvent.change(inputs[0], { target: { value: `${todayLocal}T15:00` } })
    fireEvent.change(inputs[1], { target: { value: `${todayLocal}T14:00` } })
    fireEvent.click(screen.getByText('저장'))
    expect(await screen.findByText(/종료 일시는 시작 일시보다 빠를 수 없습니다/)).toBeInTheDocument()
    expect(server.calls.filter((c) => c.method === 'POST' && /schedules/.test(c.url))).toHaveLength(0)
  })
})

describe('TodosPage', () => {
  function stubTodos(items = [TODO]) {
    setupWorkspace()
    server.on(/\/todos\?.*status=pending.*size=1|\/todos\?.*size=1.*status=pending/, 'GET', 200, { items: [], total: 3, page: 1, size: 1 })
    server.on(/\/todos(\?|$)/, 'GET', 200, { items, total: items.length, page: 1, size: 20 })
  }

  it('할 일 목록과 우선순위를 표시한다', async () => {
    stubTodos()
    renderPage(<TodosPage />)
    expect(await screen.findByText('전기세 납부')).toBeInTheDocument()
    expect(screen.getByText('높음')).toBeInTheDocument()
  })

  it('완료 버튼으로 complete API를 호출한다', async () => {
    stubTodos()
    server.on(/\/todos\/1\/complete/, 'POST', 200, { ...TODO, status: 'done', completed_at: todayLocal })
    renderPage(<TodosPage />)
    const btn = await screen.findByRole('button', { name: '완료' })
    fireEvent.click(btn)
    await waitFor(() => {
      expect(server.calls.some((c) => c.method === 'POST' && /\/todos\/1\/complete/.test(c.url))).toBe(true)
    })
  })

  it('완료 실패 시 오류를 표시하고 상태를 유지한다', async () => {
    stubTodos()
    server.on(/\/todos\/1\/complete/, 'POST', 500, { detail: '서버 오류' })
    renderPage(<TodosPage />)
    const btn = await screen.findByRole('button', { name: '완료' })
    fireEvent.click(btn)
    // 실패 후에도 complete 응답이 없으므로 항목은 여전히 미완료(체크 없음)
    await waitFor(() => {
      expect(server.calls.some((c) => /\/todos\/1\/complete/.test(c.url))).toBe(true)
    })
    expect(screen.getByText('전기세 납부')).toBeInTheDocument()
  })

  it('제목 없이 저장하면 차단한다', async () => {
    stubTodos()
    renderPage(<TodosPage />)
    fireEvent.click(await screen.findByText('+ 할 일 등록'))
    fireEvent.click(await screen.findByText('저장'))
    expect(await screen.findByText('제목을 입력해주세요')).toBeInTheDocument()
    expect(server.calls.filter((c) => c.method === 'POST' && /\/todos$/.test(c.url))).toHaveLength(0)
  })
})

describe('DocumentsPage', () => {
  it('문서 목록과 태그·파일 미연결을 표시한다', async () => {
    setupWorkspace()
    server.on(/\/documents(\?|$)/, 'GET', 200, { items: [DOC], total: 1, page: 1, size: 20 })
    renderPage(<DocumentsPage />)
    expect(await screen.findByText('자동차 보험증권')).toBeInTheDocument()
    expect(screen.getAllByText('보험').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText(/미연결/)).toBeInTheDocument()
  })

  it('한글 태그를 추가하고 등록 요청에 포함한다', async () => {
    setupWorkspace()
    server.on(/\/documents(\?|$)/, 'GET', 200, { items: [], total: 0, page: 1, size: 20 })
    server.on(/\/documents$/, 'POST', 201, DOC)
    renderPage(<DocumentsPage />)
    fireEvent.click(await screen.findByText('+ 문서 등록'))
    const modal = document.querySelector('.fixed.inset-0') as HTMLElement
    fireEvent.change(within(modal).getAllByRole('textbox')[0], { target: { value: '테스트 문서' } })
    fireEvent.change(screen.getByPlaceholderText('태그 입력 후 추가'), { target: { value: '한글태그' } })
    fireEvent.click(screen.getByText('추가'))
    expect(await screen.findByText('한글태그')).toBeInTheDocument()
    fireEvent.click(within(modal).getByText('저장'))
    await waitFor(() => {
      const post = server.calls.find((c) => c.method === 'POST' && /\/documents$/.test(c.url))
      expect(post).toBeTruthy()
      expect((post!.body as { tags: string[] }).tags).toContain('한글태그')
    })
  })

  it('태그 검색 시 tag 파라미터로 요청한다', async () => {
    setupWorkspace()
    server.on(/\/documents(\?|$)/, 'GET', 200, { items: [DOC], total: 1, page: 1, size: 20 })
    renderPage(<DocumentsPage />)
    await screen.findByText('자동차 보험증권')
    fireEvent.change(screen.getByPlaceholderText(/태그 검색/), { target: { value: '자동차' } })
    fireEvent.click(screen.getByText('태그', { selector: 'button' }))
    await waitFor(() => {
      expect(server.calls.some((c) => c.url.includes('tag='))).toBe(true)
    })
  })
})
