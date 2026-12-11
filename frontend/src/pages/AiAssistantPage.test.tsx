/** AI 업무 비서 화면 — read-only 도구 실행과 대화 메모 저장 테스트. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { MockServer } from '@/test/mock-server'
import { useAuthStore } from '@/stores/useAuthStore'
import { useWorkspaceStore } from '@/stores/useWorkspaceStore'
import AiAssistantPage from './AiAssistantPage'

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
      workspaces: [{ id: 1, name: '회사', type: 'COMPANY', role: 'owner' }],
    },
  })
  useWorkspaceStore.setState({ currentWorkspaceId: 1 })
}

function renderPage() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <AiAssistantPage />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const toolSpec = {
  code: 'b2b_sales_overview',
  name: '매출 현황 조회',
  description: '기간별 매출과 거래처별 매출을 조회합니다',
  domain: 'b2b',
  workspace_types: ['COMPANY'],
  module_code: 'sales',
  min_role: 'viewer',
  input_schema: {
    properties: {
      from_date: { type: 'string', format: 'date' },
      to_date: { type: 'string', format: 'date' },
      limit: { type: 'integer', default: 20 },
    },
  },
  output_schema: {},
  max_rows: 100,
  timeout_seconds: 10,
}

const conversation = {
  id: 7,
  workspace_id: 1,
  user_id: 1,
  title: '업무 질의',
  status: 'active',
  last_message_at: null,
  created_at: '2026-12-08T01:00:00',
  updated_at: '2026-12-08T01:00:00',
}

function installBaseHandlers() {
  server.on('/workspaces', 'GET', 200, [
    { id: 1, name: '회사', type: 'COMPANY', role: 'owner', member_count: 1 },
  ])
  server.on('/assistant/provider/status', 'GET', 200, {
    provider: 'ollama', model: 'qwen3:4b', available: true, unavailable_reason: null,
    prompt_version: 'apv1', external_enabled: false, monthly_budget_krw: 0,
    max_input_tokens: 4096, max_output_tokens: 1024, max_concurrent_jobs: 1,
    active_inferences: 0, waiting_inferences: 0, max_context_messages: 12, max_message_chars: 4000,
  })
  server.on('/assistant/tools', 'GET', 200, [toolSpec])
  server.on('/assistant/conversations', 'GET', 200, { items: [conversation], total: 1, page: 1, size: 50 })
  server.on(/\/assistant\/conversations\/7\/messages/, 'GET', 200, { items: [], total: 0, page: 1, size: 100 })
}

describe('AiAssistantPage', () => {
  beforeEach(() => {
    server.install()
    localStorage.clear()
    setAuth()
    installBaseHandlers()
  })
  afterEach(() => {
    server.restore()
    useAuthStore.setState({ accessToken: null, refreshToken: null, user: null })
    useWorkspaceStore.setState({ currentWorkspaceId: null })
  })

  it('Provider 상태와 읽기 전용 안내를 표시한다', async () => {
    renderPage()
    expect(await screen.findByText('AI 업무 비서')).toBeInTheDocument()
    expect(await screen.findByText('ollama · qwen3:4b')).toBeInTheDocument()
    expect(screen.getByText(/업무 데이터 변경이나 삭제를 수행하지 않습니다/)).toBeInTheDocument()
    expect(screen.getByText(/자연어로 업무 데이터를 질문할 수 있습니다/)).toBeInTheDocument()
    expect(await screen.findByText('매출 현황 조회')).toBeInTheDocument()
  })

  it('읽기 전용 도구를 실행하고 집계 기준·건수·출처·결과 카드를 표시한다', async () => {
    server.on('/assistant/tools/execute', 'POST', 200, () => ({
      run: {
        id: 1, conversation_id: 7, message_id: null, workspace_id: 1, user_id: 1,
        tool_code: 'b2b_sales_overview', input_json: {}, result_json: {}, status: 'completed',
        duration_ms: 4, error_code: null, executed_at: '2026-12-08T01:00:00',
      },
      result: {
        tool_code: 'b2b_sales_overview', domain: 'b2b',
        period: { from_date: null, to_date: null },
        queried_at: '2026-12-08T01:00:00', filters: {}, currency: 'KRW',
        data: {
          confirmed_sales: { count: 1, total_amount: 100000 },
          sales: [{ doc_no: 'S-1', status: 'issued', total_amount: 100000 }],
        },
        aggregation_basis: '매출 issue_date 기준. 취소 매출은 확정 매출에서 제외하고 별도 집계',
        total_count: 1, returned_count: 1, limited: false, empty: false,
        source_links: [{ label: '매출 관리', path: '/app/sales' }],
      },
    }))

    renderPage()
    const execute = await screen.findByRole('button', { name: '읽기 전용 조회 실행' })
    await userEvent.click(execute)

    expect(await screen.findByText(/매출 issue_date 기준/)).toBeInTheDocument()
    expect(screen.getByText('전체 1건')).toBeInTheDocument()
    expect(screen.getByText('S-1')).toBeInTheDocument()
    expect(screen.getAllByText('100,000원').length).toBeGreaterThan(0)
    expect(screen.getByRole('link', { name: '매출 관리에서 원본 확인' })).toHaveAttribute('href', '/app/sales')

    const call = server.calls.find((c) => c.url.includes('/assistant/tools/execute'))
    expect(call?.method).toBe('POST')
    expect(call?.body).toMatchObject({ tool_code: 'b2b_sales_overview', conversation_id: 7 })
    expect(JSON.stringify(call?.body)).not.toContain('sql')
    expect(JSON.stringify(call?.body)).not.toContain('workspace_id')
  })

  it('자연어 질문을 전송하면 ask API를 호출하고 AI 응답 상태를 표시한다', async () => {
    const userMsg = {
      id: 9, conversation_id: 7, workspace_id: 1, role: 'user', content: '이번 달 매출 알려줘',
      status: 'completed', provider: null, model: null, prompt_version: null,
      input_tokens: null, output_tokens: null, processing_ms: null, error_code: null,
      created_at: '2026-12-08T01:00:00', meta_json: null,
    }
    const assistantMsg = {
      ...userMsg, id: 10, role: 'assistant', content: '', status: 'processing',
      meta_json: { intent: 'data_query', intent_is_real_llm: true },
    }
    server.on(/\/assistant\/conversations\/7\/ask/, 'POST', 201, () => ({
      user_message: userMsg, assistant_message: assistantMsg,
    }))
    server.on(/\/assistant\/conversations\/7\/messages/, 'GET', 200, {
      items: [userMsg, assistantMsg], total: 2, page: 1, size: 100,
    })

    renderPage()
    const input = await screen.findByLabelText('AI 비서 질문 입력')
    await userEvent.type(input, '이번 달 매출 알려줘')
    await userEvent.click(screen.getByRole('button', { name: '질문 전송' }))

    await waitFor(() => {
      const call = server.calls.find((c) => c.url.includes('/assistant/conversations/7/ask') && c.method === 'POST')
      expect(call?.body).toEqual({ content: '이번 달 매출 알려줘' })
    })
    // 처리 상태가 한국어로 표시된다
    expect(await screen.findByText(/의도 분석 중/)).toBeInTheDocument()
  })

  it('완료된 AI 답변에 실제 LLM 표시·조회 도구·출처 링크를 표시한다', async () => {
    const userMsg = {
      id: 9, conversation_id: 7, workspace_id: 1, role: 'user', content: '매출 알려줘',
      status: 'completed', provider: null, model: null, prompt_version: null,
      input_tokens: null, output_tokens: null, processing_ms: null, error_code: null,
      created_at: '2026-12-08T01:00:00', meta_json: null,
    }
    const assistantMsg = {
      ...userMsg, id: 10, role: 'assistant',
      content: '이번 달 확정 매출은 1,100,000원입니다.',
      status: 'completed',
      meta_json: {
        intent: 'data_query', intent_is_real_llm: true,
        tool_runs: [{ run_id: 3, tool_code: 'b2b_sales_overview', status: 'completed' }],
        period_labels: ['이번 달'],
        source_links: [{ label: '매출 관리', path: '/app/sales' }],
      },
    }
    server.on(/\/assistant\/conversations\/7\/messages/, 'GET', 200, {
      items: [userMsg, assistantMsg], total: 2, page: 1, size: 100,
    })

    renderPage()
    expect(await screen.findByText('이번 달 확정 매출은 1,100,000원입니다.')).toBeInTheDocument()
    expect(screen.getByText('실제 LLM 분석')).toBeInTheDocument()
    expect(screen.getByText('b2b_sales_overview')).toBeInTheDocument()
    expect(screen.getByText(/조회 기간: 이번 달/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /매출 관리에서 확인/ })).toHaveAttribute('href', '/app/sales')
  })

  it('실패한 응답은 재시도 버튼으로 retry API를 호출한다', async () => {
    const userMsg = {
      id: 9, conversation_id: 7, workspace_id: 1, role: 'user', content: '매출 알려줘',
      status: 'completed', provider: null, model: null, prompt_version: null,
      input_tokens: null, output_tokens: null, processing_ms: null, error_code: null,
      created_at: '2026-12-08T01:00:00', meta_json: null,
    }
    const failedMsg = {
      ...userMsg, id: 10, role: 'assistant', content: '처리 중 오류가 발생했습니다', status: 'failed',
      meta_json: null,
    }
    server.on(/\/assistant\/conversations\/7\/messages/, 'GET', 200, {
      items: [userMsg, failedMsg], total: 2, page: 1, size: 100,
    })
    server.on(/\/assistant\/conversations\/7\/messages\/10\/retry/, 'POST', 200, () => ({
      ...failedMsg, id: 11, status: 'pending',
    }))

    renderPage()
    const retry = await screen.findByRole('button', { name: '재시도' })
    await userEvent.click(retry)
    await waitFor(() => {
      const call = server.calls.find((c) => c.url.includes('/retry') && c.method === 'POST')
      expect(call).toBeDefined()
    })
  })

  it('빈 대화에 워크스페이스 유형별 추천 질문을 표시하고 클릭 시 입력창에만 채운다', async () => {
    renderPage()
    const sug = await screen.findByTestId('suggested-questions')
    expect(sug).toBeInTheDocument()
    // COMPANY 워크스페이스 추천 확인
    expect(screen.getByText('이번 달 매출과 미수금 알려줘')).toBeInTheDocument()
    expect(screen.getByText('새로운 거래처를 등록하고 싶어')).toBeInTheDocument()

    // 클릭해도 자동 전송되지 않고 입력창에만 채워진다
    await userEvent.click(screen.getByText('이번 달 매출과 미수금 알려줘'))
    const input = screen.getByLabelText('AI 비서 질문 입력') as HTMLTextAreaElement
    expect(input.value).toBe('이번 달 매출과 미수금 알려줘')
    expect(server.calls.filter((c) => c.url.includes('/ask'))).toHaveLength(0)
  })

  it('viewer에게는 쓰기 업무 추천을 표시하지 않는다', async () => {
    useAuthStore.setState({
      accessToken: 'at',
      refreshToken: 'rt',
      user: {
        id: 1, email: 'a@b.com', display_name: '뷰어', status: 'active',
        workspaces: [{ id: 1, name: '회사', type: 'COMPANY', role: 'viewer' }],
      },
    })
    server.on('/workspaces', 'GET', 200, [
      { id: 1, name: '회사', type: 'COMPANY', role: 'viewer', member_count: 1 },
    ])
    renderPage()
    expect(await screen.findByTestId('suggested-questions')).toBeInTheDocument()
    expect(screen.getByText('이번 달 매출과 미수금 알려줘')).toBeInTheDocument()
    expect(screen.queryByText('새로운 거래처를 등록하고 싶어')).not.toBeInTheDocument()
    expect(screen.queryByText('매입 발주 초안을 작성하고 싶어')).not.toBeInTheDocument()
  })

  it('PERSONAL 워크스페이스에는 개인용 추천 질문을 표시한다', async () => {
    useAuthStore.setState({
      accessToken: 'at',
      refreshToken: 'rt',
      user: {
        id: 1, email: 'a@b.com', display_name: '개인', status: 'active',
        workspaces: [{ id: 1, name: '개인', type: 'PERSONAL', role: 'owner' }],
      },
    })
    server.on('/workspaces', 'GET', 200, [
      { id: 1, name: '개인', type: 'PERSONAL', role: 'owner', member_count: 1 },
    ])
    renderPage()
    expect(await screen.findByTestId('suggested-questions')).toBeInTheDocument()
    expect(screen.getByText('이번 달 수입과 지출 알려줘')).toBeInTheDocument()
    expect(screen.getByText('내 계좌 잔액과 카드 부채 알려줘')).toBeInTheDocument()
    expect(screen.queryByText('이번 달 매출과 미수금 알려줘')).not.toBeInTheDocument()
  })

  it('동일 제안을 참조하는 이전 메시지의 카드는 읽기 전용 이력으로 표시하고 최신 카드만 활성화한다', async () => {
    const base = {
      conversation_id: 7, workspace_id: 1, provider: null, model: null, prompt_version: null,
      input_tokens: null, output_tokens: null, processing_ms: null, error_code: null,
    }
    const userMsg = {
      ...base, id: 9, role: 'user', content: '거래처 등록해줘', status: 'completed',
      created_at: '2026-12-08T01:00:00', meta_json: null,
    }
    // 원본 제안 메시지 — proposal_id 55
    const firstProposal = {
      ...base, id: 10, role: 'assistant', content: '거래처 정보를 확인해주세요.', status: 'needs_clarification',
      created_at: '2026-12-08T01:00:10',
      meta_json: { proposal_id: 55, proposal_status: 'needs_info' },
    }
    const followUp = {
      ...base, id: 11, role: 'user', content: '이름은 테스트상사야', status: 'completed',
      created_at: '2026-12-08T01:00:20', meta_json: null,
    }
    // 후속 갱신 메시지 — 같은 proposal_id 55
    const updatedProposal = {
      ...base, id: 12, role: 'assistant', content: '제안이 갱신되었습니다.', status: 'completed',
      created_at: '2026-12-08T01:00:30',
      meta_json: { proposal_id: 55, proposal_status: 'pending_approval' },
    }
    server.on(/\/assistant\/conversations\/7\/messages/, 'GET', 200, {
      items: [userMsg, firstProposal, followUp, updatedProposal], total: 4, page: 1, size: 100,
    })
    // 최신 카드용 제안 상세
    server.on(/\/assistant\/proposals\/55/, 'GET', 200, {
      id: 55, conversation_id: 7, workspace_id: 1, action_type: 'b2b_create_customer',
      status: 'pending_approval', risk_level: 'low', version: 2,
      payload_json: { name: '테스트상사' }, validation_json: { errors: [], confirmations: [] },
      preview_json: { summary: '거래처 1건 등록' }, user_edited_json: null,
      error_detail: null, reject_reason: null,
      created_at: '2026-12-08T01:00:00', updated_at: '2026-12-08T01:00:30',
    })

    renderPage()
    // 이전 메시지는 읽기 전용 이력 노트
    expect(await screen.findByTestId('stale-proposal-note')).toBeInTheDocument()
    expect(screen.getByText(/읽기 전용 이력/)).toBeInTheDocument()
    // 최신 메시지의 카드만 활성 — 승인 버튼은 정확히 1개
    await waitFor(() => {
      expect(screen.getAllByTestId('proposal-card')).toHaveLength(1)
    })
    expect(await screen.findByRole('button', { name: '승인' })).toBeInTheDocument()
  })

  it('한국어 IME 조합 중 Enter는 전송하지 않는다', async () => {
    renderPage()
    const input = await screen.findByLabelText('AI 비서 질문 입력')
    await userEvent.type(input, '매출')
    // IME 조합 중 Enter 시뮬레이션 — isComposing=true인 keydown
    const composingEnter = new KeyboardEvent('keydown', { key: 'Enter', bubbles: true, cancelable: true })
    Object.defineProperty(composingEnter, 'isComposing', { value: true })
    input.dispatchEvent(composingEnter)
    await new Promise((r) => setTimeout(r, 100))
    expect(server.calls.filter((c) => c.url.includes('/ask'))).toHaveLength(0)
    // 입력은 유지된다
    expect((input as HTMLTextAreaElement).value).toBe('매출')
  })

  it('전송 실패 시 입력 내용이 보존된다', async () => {
    server.on(/\/assistant\/conversations\/7\/ask/, 'POST', 500, { detail: 'server error' })
    renderPage()
    const input = await screen.findByLabelText('AI 비서 질문 입력')
    await userEvent.type(input, '매출 알려줘')
    await userEvent.click(screen.getByRole('button', { name: '질문 전송' }))
    await waitFor(() => {
      expect(server.calls.filter((c) => c.url.includes('/ask') && c.method === 'POST')).toHaveLength(1)
    })
    // 실패 후에도 입력값 유지
    expect((screen.getByLabelText('AI 비서 질문 입력') as HTMLTextAreaElement).value).toBe('매출 알려줘')
    expect(await screen.findByText(/입력 내용은 입력창에 보존/)).toBeInTheDocument()
  })

})
