/** 업무 실행 제안 카드 — 상태 표시·승인 흐름·미실행 안내 테스트. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import ProposalCard from './ProposalCard'
import { MockServer } from '@/test/mock-server'
import { useAuthStore } from '@/stores/useAuthStore'
import { useWorkspaceStore } from '@/stores/useWorkspaceStore'

const server = new MockServer()

function setAuth() {
  useAuthStore.setState({
    accessToken: 'at',
    refreshToken: 'rt',
    user: {
      id: 1,
      email: 'a@b.com',
      display_name: '테스터',
      status: 'active',
      workspaces: [{ id: 1, name: '개인', type: 'PERSONAL', role: 'owner' }],
    },
  })
  useWorkspaceStore.setState({ currentWorkspaceId: 1 })
}

function renderCard(id = 42) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <ProposalCard proposalId={id} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

function proposal(overrides: Record<string, unknown> = {}) {
  return {
    id: 42,
    workspace_id: 1,
    conversation_id: 3,
    message_id: 9,
    requester_id: 1,
    approver_id: null,
    action_type: 'b2c_create_expense',
    payload_json: { txn_date: '2026-12-08', amount: '15000', memo: '점심', account_id: 5 },
    ai_extracted_json: { txn_date: '2026-12-08', amount: '15000' },
    user_edited_json: null,
    validation_json: { status: 'ok', errors: [], confirmations: [] },
    preview_json: {
      kind: 'expense', summary: '지출 15,000원 1건 등록 예정', not_executed: true,
      effects: ['계좌 잔액이 15,000원 감소합니다'], cautions: [],
    },
    risk_level: 'medium',
    status: 'pending_approval',
    version: 1,
    approval_hash: null,
    approved_at: null,
    rejected_at: null,
    reject_reason: null,
    cancelled_at: null,
    expires_at: null,
    last_editor_id: null,
    last_edit_reason: null,
    idempotency_key: 'k',
    created_at: '2026-12-08T01:00:00',
    updated_at: '2026-12-08T01:00:00',
    ...overrides,
  }
}

function mockProposal(data: Record<string, unknown>) {
  server.on('/assistant/proposals/42', 'GET', 200, data)
}

function execution(overrides: Record<string, unknown> = {}) {
  return {
    id: 77,
    pending_action_id: 42,
    workspace_id: 1,
    conversation_id: 3,
    message_id: 9,
    executor_id: 1,
    action_type: 'b2c_create_expense',
    approved_version: 1,
    approval_hash: 'hash',
    status: 'completed',
    idempotency_key: 'assistant-ui-42',
    started_at: '2026-12-08T01:02:00',
    completed_at: '2026-12-08T01:02:01',
    result_record_type: 'personal_transaction',
    result_record_id: 123,
    result_json: { amount: '15000', balance_after: '985000', type: 'expense' },
    link_path: '/app/transactions?record_id=123',
    error_code: null,
    error_detail: null,
    retry_count: 0,
    created_at: '2026-12-08T01:02:00',
    updated_at: '2026-12-08T01:02:01',
    ...overrides,
  }
}

describe('ProposalCard', () => {
  beforeEach(() => {
    setAuth()
    server.install()
  })
  afterEach(() => {
    server.restore()
    server.handlers = []
    server.calls = []
  })

  it('승인 대기 제안 — 요약·영향·미실행 안내와 승인 버튼 표시', async () => {
    mockProposal(proposal())
    renderCard()
    await waitFor(() => expect(screen.getByText('개인 지출 등록 제안')).toBeInTheDocument())
    expect(screen.getByText('승인 대기')).toBeInTheDocument()
    expect(screen.getByText('지출 15,000원 1건 등록 예정')).toBeInTheDocument()
    expect(screen.getByText('계좌 잔액이 15,000원 감소합니다')).toBeInTheDocument()
    expect(screen.getByText('금액 발생')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '승인' })).toBeEnabled()
  })

  it('승인 확인 대화상자 후 승인 API 호출 — 미실행 안내 문구 표시', async () => {
    const user = userEvent.setup()
    // 상태ful 모킹 — 승인 API 호출 전까지는 대기 상태, 호출 후에는 승인 상태로 재조회
    let approved = false
    server.on('/assistant/proposals/42', 'GET', 200, () =>
      approved ? proposal({ status: 'approved', approver_id: 1, approval_hash: 'hash' }) : proposal())
    server.on('/assistant/proposals/42/approve', 'POST', 200, () => {
      approved = true
      return proposal({ status: 'approved', approver_id: 1, approval_hash: 'hash' })
    })
    renderCard()
    await waitFor(() => expect(screen.getByRole('button', { name: '승인' })).toBeEnabled())
    await user.click(screen.getByRole('button', { name: '승인' }))
    // 확인 대화상자 — 일반 채팅 승인이 아닌 명시적 확인 절차
    await waitFor(() => expect(screen.getByText(/승인해도 실제 업무는 아직 실행되지 않으며/)).toBeInTheDocument())
    const approveButtons = screen.getAllByRole('button', { name: '승인' })
    await user.click(approveButtons[approveButtons.length - 1])  // 대화상자의 확인 버튼
    await waitFor(() => {
      const approveCalls = server.calls.filter((c) => c.url.includes('/approve') && c.method === 'POST')
      expect(approveCalls.length).toBe(1)
      expect((approveCalls[0].body as { expected_version: number }).expected_version).toBe(1)
    })
    await waitFor(() => expect(screen.getAllByText('업무 실행 제안이 승인되었습니다. 실제 업무는 아직 실행되지 않았습니다.').length).toBeGreaterThan(0))
    // 실제 업무 등록 완료 메시지는 표시되지 않아야 함
    expect(screen.queryByText(/등록 완료/)).not.toBeInTheDocument()
  })

  it('추가 정보 필요 상태 — 확인 메시지와 승인 비활성', async () => {
    mockProposal(proposal({
      status: 'needs_info',
      validation_json: {
        status: 'needs_info', errors: [],
        confirmations: [{ field: 'amount', kind: 'missing_required', label: '금액', message: '필수 정보(amount)가 필요합니다.', candidates: [] }],
      },
    }))
    renderCard()
    await waitFor(() => expect(screen.getByText('추가 정보 필요')).toBeInTheDocument())
    expect(screen.getByText(/필수 정보\(amount\)가 필요합니다/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '승인' })).toBeDisabled()
  })

  it('수정 모드 — 입력 후 저장 시 edit API가 버전과 함께 호출', async () => {
    const user = userEvent.setup()
    mockProposal(proposal())
    server.on('/assistant/proposals/42/edit', 'POST', 200, proposal({ version: 2, payload_json: { txn_date: '2026-12-08', amount: '12000', memo: '점심', account_id: 5 } }))
    renderCard()
    await waitFor(() => expect(screen.getByRole('button', { name: '수정' })).toBeEnabled())
    await user.click(screen.getByRole('button', { name: '수정' }))
    const memoInput = screen.getByLabelText('메모 수정')
    await user.clear(memoInput)
    await user.type(memoInput, '저녁')
    await user.click(screen.getByRole('button', { name: /수정 저장/ }))
    await waitFor(() => {
      const editCalls = server.calls.filter((c) => c.url.includes('/edit') && c.method === 'POST')
      expect(editCalls.length).toBe(1)
      const body = editCalls[0].body as { expected_version: number; edits: Record<string, unknown> }
      expect(body.expected_version).toBe(1)
      expect(body.edits.memo).toBe('저녁')
    })
  })

  it('만료·반려·취소 상태 — 액션 버튼 미표시', async () => {
    for (const status of ['expired', 'rejected', 'cancelled']) {
      server.handlers = []
      server.calls = []
      mockProposal(proposal({ status }))
      const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
      const { unmount } = render(
        <QueryClientProvider client={qc}>
          <MemoryRouter>
            <ProposalCard proposalId={42} />
          </MemoryRouter>
        </QueryClientProvider>,
      )
      await waitFor(() => expect(screen.queryByRole('button', { name: '승인' })).not.toBeInTheDocument())
      unmount()
    }
  })

  it('발주 초안 — 서버 계산 금액표 표시(공급가·부가세·총액)', async () => {
    mockProposal(proposal({
      action_type: 'b2b_create_purchase_draft',
      payload_json: { customer_id: 3, items: [{ product_id: 1, qty: 100, unit_price: 50000 }] },
      preview_json: {
        kind: 'purchase', summary: '매입 발주 초안 1건 생성 예정(총 5,500,000원)', not_executed: true,
        effects: ['매입 발주 초안 1건이 생성됩니다'],
        cautions: ['발주 초안 생성만으로 재고는 증가하지 않습니다'],
        amounts: {
          lines: [{ product_name: '센서', qty: 100, unit_price: 50000, amount: 5000000 }],
          supply_amount: 5000000, tax_amount: 500000, total_amount: 5500000,
        },
      },
    }))
    renderCard()
    await waitFor(() => expect(screen.getByText('매입 발주 초안 제안')).toBeInTheDocument())
    expect(screen.getByText('공급가액')).toBeInTheDocument()
    expect(screen.getByText('부가세(10%)')).toBeInTheDocument()
    expect(screen.getByText('총액(서버 계산)')).toBeInTheDocument()
    expect(screen.getByText('발주 초안 생성만으로 재고는 증가하지 않습니다')).toBeInTheDocument()
  })

  it('승인 완료 제안 — 별도 실행 확인 후 실행 API 호출 및 결과 링크 표시', async () => {
    const user = userEvent.setup()
    let executed = false
    server.on('/assistant/proposals/42', 'GET', 200, () =>
      executed
        ? proposal({ status: 'executed', approver_id: 1, approval_hash: 'hash', result_record_type: 'personal_transaction', result_record_id: 123 })
        : proposal({ status: 'approved', approver_id: 1, approval_hash: 'hash' }))
    server.on('/assistant/proposals/42/execute', 'POST', 200, () => {
      executed = true
      return execution()
    })
    server.on('/assistant/proposals/42/execution', 'GET', 200, execution())
    renderCard()

    await waitFor(() => expect(screen.getByRole('button', { name: '실제 업무 실행' })).toBeEnabled())
    expect(screen.getByText(/승인되었습니다\. 실제 업무는 아직 실행되지 않았습니다/)).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: '실제 업무 실행' }))
    await waitFor(() => expect(screen.getByText('실제 업무 실행 확인')).toBeInTheDocument())
    expect(screen.getByText(/서버에 저장된 승인 데이터만 사용/)).toBeInTheDocument()
    const executeButtons = screen.getAllByRole('button', { name: '실제 업무 실행' })
    await user.click(executeButtons[executeButtons.length - 1])

    await waitFor(() => {
      const calls = server.calls.filter((c) => c.url.includes('/execute') && c.method === 'POST')
      expect(calls.length).toBe(1)
      expect(calls[0].headers['idempotency-key']).toBe('assistant-ui-42')
      expect((calls[0].body as { confirm: boolean; expected_version: number }).confirm).toBe(true)
      expect((calls[0].body as { confirm: boolean; expected_version: number }).expected_version).toBe(1)
    })
    await waitFor(() => expect(screen.getByText('실제 업무 등록이 완료되었습니다.')).toBeInTheDocument())
    expect(screen.getByText(/personal_transaction #123/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /기존 업무 화면에서 확인/ })).toHaveAttribute('href', '/app/transactions?record_id=123')
  })

  it('실행 응답 유실 — 기존 실행 결과를 먼저 조회하고 중복 실행하지 않음', async () => {
    const user = userEvent.setup()
    server.on('/assistant/proposals/42', 'GET', 200, proposal({ status: 'approved', approver_id: 1, approval_hash: 'hash' }))
    server.on('/assistant/proposals/42/execute', 'POST', 200, () => {
      throw new TypeError('network failed after commit')
    })
    server.on('/assistant/proposals/42/execution', 'GET', 200, execution())
    renderCard()

    await waitFor(() => expect(screen.getByRole('button', { name: '실제 업무 실행' })).toBeEnabled())
    await user.click(screen.getByRole('button', { name: '실제 업무 실행' }))
    await waitFor(() => expect(screen.getByText('실제 업무 실행 확인')).toBeInTheDocument())
    const executeButtons = screen.getAllByRole('button', { name: '실제 업무 실행' })
    await user.click(executeButtons[executeButtons.length - 1])

    await waitFor(() => expect(server.count('/execute', 'POST')).toBe(1))
    await waitFor(() => expect(server.count('/execution', 'GET')).toBeGreaterThan(0))
    expect(server.count('/execute', 'POST')).toBe(1)
  })
  it('후보 선택 — 칩 클릭 시 해당 id만 edit API로 반영(첫 번째 임의 선택 없음)', async () => {
    const user = userEvent.setup()
    mockProposal(proposal({
      status: 'needs_info',
      validation_json: {
        status: 'needs_info', errors: [],
        confirmations: [{
          field: 'account_id', kind: 'ambiguous_candidate', label: '계좌',
          message: "'통장'와 정확히 일치하는 계좌이/가 없습니다. 아래 후보가 맞는지 확인해주세요.",
          candidates: [
            { id: 52, name: 'E2E 통장' },
            { id: 77, name: '외화 통장' },
          ],
        }],
      },
    }))
    server.on('/assistant/proposals/42/edit', 'POST', 200, proposal({ version: 2 }))
    renderCard()
    // 두 후보 모두 표시되고 자동 선택되지 않음 — 사용자가 두 번째를 직접 선택
    await waitFor(() => expect(screen.getByRole('button', { name: /외화 통장 선택/ })).toBeInTheDocument())
    expect(screen.getByRole('button', { name: /E2E 통장 선택/ })).toBeInTheDocument()
    await user.click(screen.getByRole('button', { name: /외화 통장 선택/ }))
    await waitFor(() => {
      const editCalls = server.calls.filter((c) => c.url.includes('/edit') && c.method === 'POST')
      expect(editCalls.length).toBe(1)
      const body = editCalls[0].body as { edits: Record<string, unknown>; edit_reason: string }
      expect(body.edits).toEqual({ account_id: 77 })
      expect(body.edit_reason).toBe('후보 선택')
    })
  })

  it('다중 품목 — 상품·수량·단가 표와 미입력 경고 표시', async () => {
    mockProposal(proposal({
      payload_json: {
        supplier_name: 'ABC상사', order_date: '2026-12-09',
        items: [
          { product_id: 1, product_name: '복사용지', qty: 10, unit_price: 5000 },
          { product_id: 2, product_name: '토너', qty: null, unit_price: null },
        ],
      },
    }))
    renderCard()
    await waitFor(() => expect(screen.getByText('품목 2건')).toBeInTheDocument())
    expect(screen.getByText('복사용지')).toBeInTheDocument()
    expect(screen.getByText('토너')).toBeInTheDocument()
    expect(screen.getByText('5,000원')).toBeInTheDocument()
    expect(screen.getAllByText('미입력').length).toBeGreaterThanOrEqual(2) // 수량·단가 미입력 경고
  })

})
