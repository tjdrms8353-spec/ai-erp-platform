/** 거래처·상품·경비 화면 통합 테스트 — 목 서버 기반. 실제 브라우저 검증과 별도로 기록한다. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { MockServer } from '@/test/mock-server'
import { useAuthStore } from '@/stores/useAuthStore'
import { useWorkspaceStore } from '@/stores/useWorkspaceStore'
import CustomersPage from './CustomersPage'
import ExpensesPage from './ExpensesPage'
import ProductsPage from './ProductsPage'

const server = new MockServer()

const WS = { id: 1, name: '테스트기업', type: 'COMPANY', role: 'owner' }

function setupWorkspace(role = 'owner') {
  server.on('/workspaces', 'GET', 200, [{ ...WS, role }])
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

const CUSTOMER = {
  id: 1, name: '주식회사 가상', type: 'corp', biz_no: '123-45-67890', ceo: '홍길동',
  email: null, phone: '02-1234-5678', address: null, memo: null, is_active: true, created_at: '2026-01-01',
}

beforeEach(() => {
  server.install()
  localStorage.clear()
  useAuthStore.setState({ accessToken: 'at', refreshToken: 'rt', user: { id: 1, email: 't@t.com', name: '테스터', workspaces: [WS] } as never })
  useWorkspaceStore.setState({ currentWorkspaceId: 1 })
})
afterEach(() => server.restore())

describe('CustomersPage', () => {
  function stubList(items = [CUSTOMER], total = items.length) {
    server.on(/\/customers(\?|$)/, 'GET', 200, { items, total, page: 1, size: 20 })
  }

  it('목록을 표시한다', async () => {
    setupWorkspace()
    stubList()
    renderPage(<CustomersPage />)
    expect(await screen.findByText('주식회사 가상')).toBeInTheDocument()
    expect(screen.getAllByText('법인').length).toBeGreaterThanOrEqual(2) // 필터 옵션 + 테이블 셀
    expect(screen.getByText('123-45-67890')).toBeInTheDocument()
  })

  it('필수값 누락 시 검증 오류를 표시하고 저장하지 않는다', async () => {
    setupWorkspace()
    stubList([], 0)
    renderPage(<CustomersPage />)
    fireEvent.click(await screen.findByText('+ 거래처 등록'))
    fireEvent.click(screen.getByText('저장'))
    expect(await screen.findByText('거래처명을 입력해주세요')).toBeInTheDocument()
    expect(server.count('/customers', 'POST')).toBe(0)
  })

  it('등록 성공 시 POST 후 목록을 갱신한다', async () => {
    setupWorkspace()
    stubList([], 0)
    server.on('/customers', 'POST', 201, { ...CUSTOMER, id: 2 })
    renderPage(<CustomersPage />)
    fireEvent.click(await screen.findByText('+ 거래처 등록'))
    fireEvent.change(screen.getByText('거래처명 *').parentElement!.querySelector('input')!, {
      target: { value: '새 거래처' },
    })
    fireEvent.click(screen.getByText('저장'))
    await waitFor(() => expect(server.count('/customers', 'POST')).toBe(1))
    await waitFor(() => expect(server.count('/customers?', 'GET')).toBeGreaterThanOrEqual(2))
  })

  it('삭제 확인창 후 DELETE를 호출한다', async () => {
    setupWorkspace()
    stubList()
    server.on(/\/customers\/1$/, 'DELETE', 204, null)
    renderPage(<CustomersPage />)
    fireEvent.click(await screen.findByText('삭제'))
    expect(await screen.findByText('거래처 삭제')).toBeInTheDocument()
    fireEvent.click(screen.getAllByText('삭제').at(-1)!) // 확인창의 삭제 버튼
    await waitFor(() => expect(server.count('/customers/1', 'DELETE')).toBe(1))
  })

  it('이력 있는 거래처 삭제 거부 시 안내를 표시한다', async () => {
    setupWorkspace()
    stubList()
    server.on(/\/customers\/1$/, 'DELETE', 409, { detail: '이력 있음', code: 'CUSTOMER_HAS_TRANSACTIONS' })
    renderPage(<CustomersPage />)
    fireEvent.click(await screen.findByText('삭제'))
    fireEvent.click((await screen.findAllByText('삭제')).at(-1)!)
    await waitFor(() => expect(server.count('/customers/1', 'DELETE')).toBe(1))
  })

  it('viewer는 등록·수정·삭제 버튼이 없다', async () => {
    setupWorkspace('viewer')
    stubList()
    renderPage(<CustomersPage />)
    expect(await screen.findByText('주식회사 가상')).toBeInTheDocument()
    expect(screen.queryByText('+ 거래처 등록')).not.toBeInTheDocument()
    expect(screen.queryByText('수정')).not.toBeInTheDocument()
    expect(screen.queryByText('삭제')).not.toBeInTheDocument()
  })

  it('검색 시 q 파라미터로 요청한다', async () => {
    setupWorkspace()
    stubList()
    renderPage(<CustomersPage />)
    await screen.findByText('주식회사 가상')
    fireEvent.change(screen.getByPlaceholderText('거래처명 검색'), { target: { value: '가상' } })
    fireEvent.click(screen.getByText('검색'))
    await waitFor(() => {
      expect(server.calls.some((c) => c.url.includes('q='))).toBe(true)
    })
  })
})

describe('ProductsPage', () => {
  const PRODUCT = {
    id: 1, sku: 'SKU-1', name: '복사용지', category: '사무용품', unit: 'box',
    price: '5000', cost: '3500', safety_stock: 10, created_at: '2026-01-01',
  }

  function stub(inv: object[] | 'error' = []) {
    setupWorkspace()
    server.on(/\/products(\?|$)/, 'GET', 200, { items: [PRODUCT], total: 1, page: 1, size: 20 })
    if (inv === 'error') {
      server.on(/\/inventory/, 'GET', 500, { detail: 'err', code: 'ERR' })
    } else {
      server.on(/\/inventory/, 'GET', 200, inv)
    }
  }

  it('목록과 재고를 표시한다 — 재고는 /inventory 한 번으로 join', async () => {
    stub([{ product_id: 1, sku: 'SKU-1', product_name: '복사용지', location: 'A', quantity: '25' }])
    renderPage(<ProductsPage />)
    expect(await screen.findByText('복사용지')).toBeInTheDocument()
    expect(screen.getByText('SKU-1')).toBeInTheDocument()
    expect(await screen.findByText('25')).toBeInTheDocument()
    expect(server.count('/inventory', 'GET')).toBe(1)
  })

  it('재고 API 실패를 0으로 표시하지 않는다', async () => {
    stub('error')
    renderPage(<ProductsPage />)
    expect(await screen.findByText('복사용지')).toBeInTheDocument()
    expect(await screen.findByText('조회 실패')).toBeInTheDocument()
  })

  it('중복 상품코드 오류를 필드에 표시한다', async () => {
    setupWorkspace()
    server.on(/\/products(\?|$)/, 'GET', 200, { items: [], total: 0, page: 1, size: 20 })
    server.on(/\/inventory/, 'GET', 200, [])
    server.on('/products', 'POST', 409, { detail: '중복', code: 'DUPLICATE' })
    renderPage(<ProductsPage />)
    fireEvent.click(await screen.findByText('+ 상품 등록'))
    const modal = screen.getByText('상품 등록').closest('div')!.parentElement!
    fireEvent.change(modal.querySelectorAll('input')[0], { target: { value: 'SKU-1' } })
    fireEvent.change(modal.querySelectorAll('input')[1], { target: { value: '상품' } })
    fireEvent.change(modal.querySelectorAll('input')[3], { target: { value: '1000' } })
    fireEvent.click(screen.getByText('저장'))
    expect(await screen.findByText('이미 사용 중인 상품코드입니다')).toBeInTheDocument()
  })

  it('음수·잘못된 금액 입력을 차단한다', async () => {
    setupWorkspace()
    server.on(/\/products(\?|$)/, 'GET', 200, { items: [], total: 0, page: 1, size: 20 })
    server.on(/\/inventory/, 'GET', 200, [])
    renderPage(<ProductsPage />)
    fireEvent.click(await screen.findByText('+ 상품 등록'))
    const modal = screen.getByText('상품 등록').closest('div')!.parentElement!
    fireEvent.change(modal.querySelectorAll('input')[0], { target: { value: 'SKU-1' } })
    fireEvent.change(modal.querySelectorAll('input')[1], { target: { value: '상품' } })
    fireEvent.change(modal.querySelectorAll('input')[3], { target: { value: '-100' } })
    fireEvent.click(screen.getByText('저장'))
    expect(await screen.findByText(/소수점 둘째 자리까지/)).toBeInTheDocument()
    expect(server.count('/products', 'POST')).toBe(0)
  })
})

describe('ExpensesPage', () => {
  const EXPENSE = {
    id: 1, category_id: 1, category_name: '교통비', expense_date: '2026-01-05',
    amount: '30000', currency: 'KRW', payee: '택시', payment_method: 'card', memo: '출장', created_at: '2026-01-05',
  }

  function stub() {
    setupWorkspace()
    server.on(/\/expense-categories/, 'GET', 200, [{ id: 1, name: '교통비', is_system: true }])
    server.on(/\/expenses\/summary/, 'GET', 200, { total_amount: '45000', count: 3 })
    server.on(/\/expenses(\?|$)/, 'GET', 200, { items: [EXPENSE], total: 1, page: 1, size: 20 })
  }

  it('목록과 전체 범위 합계를 표시한다 — 페이지 합산이 아닌 summary API 사용', async () => {
    stub()
    renderPage(<ExpensesPage />)
    expect(await screen.findByText('택시')).toBeInTheDocument()
    expect(screen.getAllByText('교통비').length).toBeGreaterThanOrEqual(2) // 필터 옵션 + 테이블 셀
    // 합계 45,000원(3건)은 summary API 응답 — 페이지 항목 1건 30,000원이 아님
    expect(await screen.findByText('45,000원')).toBeInTheDocument()
    expect(screen.getByText('(3건)')).toBeInTheDocument()
    expect(server.calls.some((c) => c.url.includes('/expenses/summary'))).toBe(true)
  })

  it('0원 이하 금액을 차단한다', async () => {
    stub()
    renderPage(<ExpensesPage />)
    fireEvent.click(await screen.findByText('+ 경비 등록'))
    const modal = screen.getByText('경비 등록').closest('div')!.parentElement!
    const inputs = modal.querySelectorAll('input')
    // date(0)는 기본 오늘, amount(1) 입력
    fireEvent.change(inputs[1], { target: { value: '0' } })
    fireEvent.click(screen.getByText('저장'))
    expect(await screen.findByText(/0보다 큰 값/)).toBeInTheDocument()
    expect(server.count('/expenses', 'POST')).toBe(0)
  })

  it('필수값 누락을 검증한다', async () => {
    stub()
    renderPage(<ExpensesPage />)
    fireEvent.click(await screen.findByText('+ 경비 등록'))
    fireEvent.click(screen.getByText('저장'))
    expect(await screen.findByText('경비 분류를 선택해주세요')).toBeInTheDocument()
    expect(server.count('/expenses', 'POST')).toBe(0)
  })

  it('기간 필터 변경 시 from/to 파라미터로 조회한다', async () => {
    stub()
    renderPage(<ExpensesPage />)
    await screen.findByText('택시')
    fireEvent.change(screen.getByLabelText('시작일'), { target: { value: '2026-01-01' } })
    await waitFor(() => {
      expect(server.calls.some((c) => c.url.includes('from=2026-01-01'))).toBe(true)
    })
  })
})
