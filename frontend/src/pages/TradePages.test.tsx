/** 매출·발주·재고·미수금 화면 통합 테스트 — 목 서버 기반. 실제 브라우저 검증과 별도로 기록한다. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { MockServer } from '@/test/mock-server'
import { useAuthStore } from '@/stores/useAuthStore'
import { useWorkspaceStore } from '@/stores/useWorkspaceStore'
import InventoryPage from './InventoryPage'
import PurchasesPage from './PurchasesPage'
import ReceivablesPage from './ReceivablesPage'
import SalesPage from './SalesPage'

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
  id: 1, name: '고객사A', type: 'corp', biz_no: null, ceo: null, email: null, phone: null,
  address: null, memo: null, is_active: true, relation: 'customer', created_at: '2026-01-01',
}
const SUPPLIER = { ...CUSTOMER, id: 2, name: '공급사B', relation: 'supplier' }
const PRODUCT = {
  id: 1, sku: 'P001', name: '테스트상품', category: null, unit: 'ea', price: '100000', cost: '50000',
  safety_stock: 10, is_active: true, description: null, track_inventory: true, created_at: '2026-01-01',
}

const SALE = {
  id: 10, customer_id: 1, customer_name: '고객사A', doc_no: 'SALE-00010', issue_date: '2026-02-01',
  status: 'quote', supply_amount: '3000000', tax_amount: '300000', total_amount: '3300000',
  paid_amount: '0', balance: '3300000', memo: null, shipped_at: null, created_at: '2026-02-01',
  items: [{ id: 100, product_id: 1, description: '테스트상품', qty: '30', unit_price: '100000', amount: '3000000' }],
}

const PURCHASE = {
  id: 20, customer_id: 2, supplier_name: '공급사B', doc_no: 'PO-00020', order_date: '2026-02-01',
  expected_date: '2026-02-10', status: 'ordered', supply_amount: '5000000', tax_amount: '500000',
  total_amount: '5500000', memo: null, created_at: '2026-02-01',
  items: [{ id: 200, product_id: 1, description: '테스트상품', qty: '100', unit_price: '50000', amount: '5000000', received_qty: '40', remaining_qty: '60' }],
}

beforeEach(() => {
  server.install()
  localStorage.clear()
  useAuthStore.setState({ accessToken: 'at', refreshToken: 'rt', user: { id: 1, email: 't@t.com', name: '테스터', workspaces: [WS] } as never })
  useWorkspaceStore.setState({ currentWorkspaceId: 1 })
})
afterEach(() => server.restore())

function stubCommon() {
  setupWorkspace()
  server.on(/\/customers(\?|$)/, 'GET', 200, { items: [CUSTOMER, SUPPLIER], total: 2, page: 1, size: 200 })
  server.on(/\/products(\?|$)/, 'GET', 200, { items: [PRODUCT], total: 1, page: 1, size: 200 })
}

describe('SalesPage', () => {
  it('매출 목록에 번호·거래처·금액·상태를 표시한다', async () => {
    stubCommon()
    server.on(/\/sales(\?|$)/, 'GET', 200, { items: [SALE], total: 1, page: 1, size: 20 })
    renderPage(<SalesPage />)
    expect(await screen.findByText('SALE-00010')).toBeInTheDocument()
    expect(screen.getAllByText('고객사A').length).toBeGreaterThanOrEqual(1)
    expect(screen.getAllByText(/3,300,000/).length).toBeGreaterThanOrEqual(1)
  })

  it('견적 등록 모달에서 필수값 검증을 한다', async () => {
    stubCommon()
    server.on(/\/sales(\?|$)/, 'GET', 200, { items: [], total: 0, page: 1, size: 20 })
    renderPage(<SalesPage />)
    fireEvent.click(await screen.findByText('+ 견적 작성'))
    const save = await screen.findByText(/^저장$/)
    fireEvent.click(save)
    expect(await screen.findByText(/고객사를 선택|거래처를 선택/)).toBeInTheDocument()
    expect(server.calls.filter((c) => c.method === 'POST' && c.url.includes('/sales'))).toHaveLength(0)
  })

  it('매출 상세에서 확정 버튼으로 상태 전이를 요청한다', async () => {
    stubCommon()
    server.on(/\/sales(\?|$)/, 'GET', 200, { items: [SALE], total: 1, page: 1, size: 20 })
    server.on(/\/sales\/10$/, 'GET', 200, SALE)
    server.on(/\/sales\/10\/payments/, 'GET', 200, [])
    server.on(/\/sales\/10\/issue/, 'POST', 200, { ...SALE, status: 'issued' })
    renderPage(<SalesPage />)
    fireEvent.click(await screen.findByText('SALE-00010'))
    const confirmBtn = await screen.findByText('매출 확정')
    fireEvent.click(confirmBtn)
    const dialogBtn = await screen.findByText('확정', { selector: 'button' })
    fireEvent.click(dialogBtn)
    await waitFor(() => {
      expect(server.calls.some((c) => c.method === 'POST' && /\/sales\/10\/issue/.test(c.url))).toBe(true)
    })
  })
})

describe('PurchasesPage', () => {
  it('발주 목록과 입고 진행률을 표시한다', async () => {
    stubCommon()
    server.on(/\/purchases(\?|$)/, 'GET', 200, { items: [PURCHASE], total: 1, page: 1, size: 20 })
    renderPage(<PurchasesPage />)
    expect(await screen.findByText('PO-00020')).toBeInTheDocument()
    expect(screen.getByText('공급사B')).toBeInTheDocument()
    expect(screen.getByText('40%')).toBeInTheDocument()
  })

  it('입고 등록에서 잔여 초과 수량을 차단한다', async () => {
    stubCommon()
    server.on(/\/purchases(\?|$)/, 'GET', 200, { items: [PURCHASE], total: 1, page: 1, size: 20 })
    server.on(/\/purchases\/20$/, 'GET', 200, PURCHASE)
    server.on(/\/purchases\/20\/receipts/, 'GET', 200, [])
    renderPage(<PurchasesPage />)
    fireEvent.click(await screen.findByText('PO-00020'))
    fireEvent.click(await screen.findByText('입고 등록'))
    const input = await screen.findByPlaceholderText('0')
    fireEvent.change(input, { target: { value: '999' } })
    fireEvent.click(screen.getByText('입고 등록', { selector: 'button' }))
    expect(await screen.findByText(/초과할 수 없습니다/)).toBeInTheDocument()
    expect(server.calls.filter((c) => c.method === 'POST' && /receipts/.test(c.url))).toHaveLength(0)
  })

  it('정상 입고 수량은 서버에 등록하고 멱등키를 보낸다', async () => {
    stubCommon()
    server.on(/\/purchases(\?|$)/, 'GET', 200, { items: [PURCHASE], total: 1, page: 1, size: 20 })
    server.on(/\/purchases\/20$/, 'GET', 200, PURCHASE)
    server.on(/\/purchases\/20\/receipts/, 'GET', 200, [])
    server.on(/\/purchases\/20\/receipts/, 'POST', 200, { id: 1 })
    renderPage(<PurchasesPage />)
    fireEvent.click(await screen.findByText('PO-00020'))
    fireEvent.click(await screen.findByText('입고 등록'))
    const input = await screen.findByPlaceholderText('0')
    fireEvent.change(input, { target: { value: '60' } })
    fireEvent.click(screen.getByText('입고 등록', { selector: 'button' }))
    await waitFor(() => {
      const post = server.calls.find((c) => c.method === 'POST' && /\/purchases\/20\/receipts/.test(c.url))
      expect(post).toBeTruthy()
      expect(post!.headers['idempotency-key']).toBeTruthy()
    })
  })
})

describe('InventoryPage', () => {
  it('재고 현황에서 재고 관리 상품의 수량을 표시한다', async () => {
    stubCommon()
    server.on(/\/inventory$/, 'GET', 200, [{ product_id: 1, quantity: '75' }])
    renderPage(<InventoryPage />)
    expect(await screen.findByText('테스트상품')).toBeInTheDocument()
    expect(await screen.findByText('75')).toBeInTheDocument()
  })

  it('재고 미관리 상품은 수량 대신 관리 대상 아님으로 표시한다', async () => {
    stubCommon()
    server.on(/\/inventory$/, 'GET', 200, [])
    server.on(/\/products(\?|$)/, 'GET', 200, {
      items: [{ ...PRODUCT, track_inventory: false, id: 2, sku: 'P002', name: '서비스상품' }], total: 1, page: 1, size: 200,
    })
    renderPage(<InventoryPage />)
    expect(await screen.findByText('서비스상품')).toBeInTheDocument()
    expect(await screen.findByText('관리 대상 아님')).toBeInTheDocument()
  })

  it('재고 조정 시 사유 없이 제출하면 차단한다', async () => {
    stubCommon()
    server.on(/\/inventory$/, 'GET', 200, [{ product_id: 1, quantity: '75' }])
    renderPage(<InventoryPage />)
    fireEvent.click(await screen.findByText('재고 조정'))
    const qtyInput = await screen.findByPlaceholderText('0')
    fireEvent.change(qtyInput, { target: { value: '5' } })
    fireEvent.click(screen.getByText('조정', { selector: 'button' }))
    expect(await screen.findByText(/조정 사유를 입력/)).toBeInTheDocument()
    expect(server.calls.filter((c) => c.method === 'POST' && /adjust/.test(c.url))).toHaveLength(0)
  })

  it('현재 재고보다 많은 차감을 차단한다', async () => {
    stubCommon()
    server.on(/\/inventory$/, 'GET', 200, [{ product_id: 1, quantity: '75' }])
    renderPage(<InventoryPage />)
    fireEvent.click(await screen.findByText('재고 조정'))
    const qtyInput = await screen.findByPlaceholderText('0')
    fireEvent.change(qtyInput, { target: { value: '100' } })
    // 감소 선택
    const select = screen.getByDisplayValue('증가')
    fireEvent.change(select, { target: { value: 'decrease' } })
    const reasonInput = screen.getByPlaceholderText(/파손 폐기/)
    fireEvent.change(reasonInput, { target: { value: '테스트' } })
    fireEvent.click(screen.getByText('조정', { selector: 'button' }))
    expect(await screen.findByText(/많이 차감할 수 없습니다/)).toBeInTheDocument()
  })
})

describe('ReceivablesPage', () => {
  it('서버 집계 기준 미수금 합계를 표시한다', async () => {
    setupWorkspace()
    server.on(/\/sales\/receivables/, 'GET', 200, {
      total_receivable: '2300000',
      items: [{ sale_id: 10, doc_no: 'SALE-00010', customer_name: '고객사A', issue_date: '2026-02-01', total_amount: '3300000', paid_amount: '1000000', balance: '2300000' }],
    })
    server.on(/\/sales\/receivables\/by-customer/, 'GET', 200, [
      { customer_id: 1, customer_name: '고객사A', total_receivable: '2300000' },
    ])
    renderPage(<ReceivablesPage />)
    await waitFor(() => {
      expect(screen.getAllByText(/2,300,000/).length).toBeGreaterThanOrEqual(1)
    })
  })
})
