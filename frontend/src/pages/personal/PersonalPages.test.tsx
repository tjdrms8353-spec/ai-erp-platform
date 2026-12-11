/** 개인 계좌·거래·카테고리·소비 분석 화면 테스트 — 목 서버 기반. 실제 브라우저 검증과 별도로 기록한다. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { MockServer } from '@/test/mock-server'
import { useAuthStore } from '@/stores/useAuthStore'
import { useWorkspaceStore } from '@/stores/useWorkspaceStore'
import AccountsPage from './AccountsPage'
import CategoriesPage from './CategoriesPage'
import TransactionsPage from './TransactionsPage'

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

const ACCOUNT = {
  id: 1, name: '생활비 통장', type: 'bank', initial_balance: '0', balance: '1850000',
  is_active: true, created_at: '2026-01-01',
}
const CARD = {
  id: 2, name: '신용카드', type: 'card', initial_balance: '0', balance: '150000',
  is_active: true, created_at: '2026-01-01',
}
const CATEGORY_IN = { id: 1, name: '급여', type: 'income', is_system: true, is_active: true }
const CATEGORY_OUT = { id: 5, name: '식비', type: 'expense', is_system: true, is_active: true }
const TXN = {
  id: 1, account_id: 1, account_name: '생활비 통장', category_id: 5, category_name: '식비',
  txn_date: '2026-02-01', type: 'expense', amount: '80000', payment_method: null, memo: '점심',
  created_at: '2026-02-01',
}

beforeEach(() => {
  server.install()
  localStorage.clear()
  useAuthStore.setState({ accessToken: 'at', refreshToken: 'rt', user: { id: 1, email: 't@t.com', name: '테스터', workspaces: [WS] } as never })
  useWorkspaceStore.setState({ currentWorkspaceId: 2 })
})
afterEach(() => server.restore())

describe('AccountsPage', () => {
  it('계좌 목록과 자산 요약을 표시하고 카드는 분리한다', async () => {
    setupWorkspace()
    server.on(/\/accounts$/, 'GET', 200, [ACCOUNT, CARD])
    server.on(/\/accounts\/balance-summary/, 'GET', 200, {
      by_type: { cash: '0', bank: '1850000', card: '150000' },
      asset_total: '1850000', card_balance_total: '150000',
    })
    renderPage(<AccountsPage />)
    expect(await screen.findByText('생활비 통장')).toBeInTheDocument()
    expect(screen.getByText('신용카드')).toBeInTheDocument()
    expect(screen.getByText('전체 자산(현금+은행)')).toBeInTheDocument()
    expect(screen.getByText('카드 사용액(부채)')).toBeInTheDocument()
  })

  it('계좌 등록 시 계좌명 필수 검증을 한다', async () => {
    setupWorkspace()
    server.on(/\/accounts$/, 'GET', 200, [])
    server.on(/\/accounts\/balance-summary/, 'GET', 200, { by_type: {}, asset_total: '0', card_balance_total: '0' })
    renderPage(<AccountsPage />)
    fireEvent.click(await screen.findByText('+ 계좌 등록'))
    fireEvent.click(await screen.findByText('저장'))
    expect(await screen.findByText('계좌명을 입력해주세요')).toBeInTheDocument()
    expect(server.calls.filter((c) => c.method === 'POST' && /\/accounts$/.test(c.url))).toHaveLength(0)
  })
})

describe('TransactionsPage', () => {
  function stubCommon() {
    setupWorkspace()
    server.on(/\/accounts$/, 'GET', 200, [ACCOUNT])
    server.on(/\/categories/, 'GET', 200, [CATEGORY_IN, CATEGORY_OUT])
  }

  it('거래 목록에 수입·지출을 구분해 표시한다', async () => {
    stubCommon()
    server.on(/\/transactions(\?|$)/, 'GET', 200, { items: [TXN], total: 1, page: 1, size: 20 })
    renderPage(<TransactionsPage />)
    expect(await screen.findByText('식비')).toBeInTheDocument()
    expect(screen.getAllByText('지출').length).toBeGreaterThanOrEqual(1)
    expect(screen.getByText(/-80,000/)).toBeInTheDocument()
  })

  it('필수값 없이 저장하면 검증 오류를 표시한다', async () => {
    stubCommon()
    server.on(/\/transactions(\?|$)/, 'GET', 200, { items: [], total: 0, page: 1, size: 20 })
    renderPage(<TransactionsPage />)
    fireEvent.click(await screen.findByText('+ 거래 등록'))
    fireEvent.click(await screen.findByText('저장'))
    expect(await screen.findByText('계좌를 선택해주세요')).toBeInTheDocument()
    expect(server.calls.filter((c) => c.method === 'POST' && /\/transactions$/.test(c.url))).toHaveLength(0)
  })

  it('유형을 바꾸면 해당 유형의 카테고리만 보인다', async () => {
    stubCommon()
    server.on(/\/transactions(\?|$)/, 'GET', 200, { items: [], total: 0, page: 1, size: 20 })
    renderPage(<TransactionsPage />)
    fireEvent.click(await screen.findByText('+ 거래 등록'))
    // 기본 지출 — 식비 보임, 급여 없음
    const select = (await screen.findAllByRole('combobox')).find((el) => el.innerHTML.includes('식비'))
    expect(select).toBeTruthy()
    expect(select!.innerHTML).not.toContain('급여')
    // 수입으로 변경 — 급여 보임
    fireEvent.click(screen.getByText('수입', { selector: 'button' }))
    await waitFor(() => {
      const sel2 = screen.getAllByRole('combobox').find((el) => el.innerHTML.includes('선택 안 함'))
      expect(sel2!.innerHTML).toContain('급여')
      expect(sel2!.innerHTML).not.toContain('식비')
    })
  })

  it('거래 등록 시 멱등키를 보낸다', async () => {
    stubCommon()
    server.on(/\/transactions(\?|$)/, 'GET', 200, { items: [], total: 0, page: 1, size: 20 })
    server.on(/\/transactions$/, 'POST', 201, TXN)
    renderPage(<TransactionsPage />)
    fireEvent.click(await screen.findByText('+ 거래 등록'))
    const accountSelect = (await screen.findAllByRole('combobox')).find((el) => el.innerHTML.includes('계좌 선택'))!
    fireEvent.change(accountSelect, { target: { value: '1' } })
    fireEvent.change(screen.getByPlaceholderText('0'), { target: { value: '50000' } })
    fireEvent.click(screen.getByText('저장'))
    await waitFor(() => {
      const post = server.calls.find((c) => c.method === 'POST' && /\/transactions$/.test(c.url))
      expect(post).toBeTruthy()
      expect(post!.headers['idempotency-key']).toBeTruthy()
    })
  })
})

describe('CategoriesPage', () => {
  it('기본 카테고리는 보호 표시하고 수정 버튼을 숨긴다', async () => {
    setupWorkspace()
    server.on(/\/categories/, 'GET', 200, [
      CATEGORY_IN, CATEGORY_OUT,
      { id: 20, name: '용돈', type: 'income', is_system: false, is_active: true },
    ])
    renderPage(<CategoriesPage />)
    expect(await screen.findByText('급여')).toBeInTheDocument()
    expect(screen.getAllByText('기본').length).toBeGreaterThanOrEqual(2)
    expect(screen.getAllByText(/기본 카테고리는 변경할 수 없습니다/).length).toBeGreaterThanOrEqual(1)
    // 사용자 정의 카테고리는 수정 가능
    expect(screen.getByText('용돈')).toBeInTheDocument()
    expect(screen.getByText('수정')).toBeInTheDocument()
  })

  it('카테고리 등록 시 이름 필수 검증을 한다', async () => {
    setupWorkspace()
    server.on(/\/categories/, 'GET', 200, [])
    renderPage(<CategoriesPage />)
    fireEvent.click(await screen.findByText('+ 카테고리 등록'))
    fireEvent.click(await screen.findByText('저장'))
    expect(await screen.findByText('카테고리명을 입력해주세요')).toBeInTheDocument()
    expect(server.calls.filter((c) => c.method === 'POST')).toHaveLength(0)
  })
})
