/** 4단계-6C/6D 검토 화면 — 원본값 보존, 6,501→6,500 수정, 승인/등록 분리 검증. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { invalidateKeysForTarget } from '@/api/reviews'
import { MockServer } from '@/test/mock-server'
import ReviewCenter from './ReviewCenter'

const server = new MockServer()

function reviewJob() {
  return {
    id: 1,
    workspace_id: 1,
    status: 'validated',
    doc_type_code: 'receipt',
    target_code: 'b2c_transaction',
    direction: 'unknown',
    uploaded_file_id: 1,
    ai_analysis_id: 1,
    mapping_job_id: 1,
    version: 3,
    edited_data: {
      amount: '6501',
      type: 'expense',
      account_id: 1,
      category_id: 1,
      txn_date: '2026-01-15',
    },
    validation: { errors: [], warnings: [], fatal: false },
    warnings: [],
    edit_history: [],
    approved_version: null,
    approver_id: null,
    approved_at: null,
    reject_reason: null,
    registered_record_type: null,
    registered_record_id: null,
    registered_at: null,
    registered_payload: null,
    register_error_code: null,
    register_error_detail: null,
    register_attempts: 0,
    created_at: '2026-01-15T00:00:00',
    updated_at: '2026-01-15T00:00:00',
  }
}

function reviewDetail() {
  return {
    ...reviewJob(),
    source: {
      file_name: 'receipt.pdf',
      file_id: 1,
      ocr_job_id: 1,
      extracted_fields: { total_amount: '6501', vendor_name: '테스트 상점' },
      mapping_result: { amount: { value: '6501' }, account_id: { value: 1 } },
      original_mapping_errors: [],
    },
    impact_preview: {
      target_code: 'b2c_transaction',
      impacts: ['계좌(생활비) 잔액 6,500원 감소 예정'],
      note: '미리보기는 실제 업무 상태를 변경하지 않습니다',
      is_registration: false,
    },
  }
}

function renderCenter() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={qc}>
      <MemoryRouter>
        <ReviewCenter wsId={1} canWrite focusReviewId={1} />
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

describe('ReviewCenter', () => {
  beforeEach(() => {
    server.install()
    server.on(/\/api\/v1\/reviews\?/, 'GET', 200, { items: [reviewJob()], total: 1, page: 1, size: 10 })
    server.on(/\/api\/v1\/reviews\/1$/, 'GET', 200, () => reviewDetail())
    server.on(/\/api\/v1\/mapping\/jobs\/1$/, 'GET', 200, {
      id: 1,
      uploaded_file_id: 1,
      ai_analysis_id: 1,
      status: 'review',
      doc_type_code: 'receipt',
      target_code: 'b2c_transaction',
      direction: 'unknown',
      doc_type_version: 1,
      warnings: [],
      errors: [],
      duplicates: { level: 'none', matches: [], review_required: false, summary: '' },
      remap_of_id: null,
      mapped_data: {},
      candidates: {},
      validation: {},
    })
    server.on(/\/api\/v1\/files\/1$/, 'GET', 200, {
      id: 1, original_name: 'receipt.pdf', mime_type: 'application/pdf', extension: 'pdf', size: 100,
      sha256: 'x', status: 'ready', created_at: '2026-01-15', duplicate: false,
    })
    server.on(/\/api\/v1\/ocr\/jobs\/1$/, 'GET', 200, {
      id: 1, uploaded_file_id: 1, status: 'completed', engine: 'tesseract', engine_version: '5',
      languages: 'kor+eng', total_pages: 1, processed_pages: 1, confidence: 95, warnings: [],
      error_code: null, error_detail: null, retry_count: 0, elapsed_ms: 100,
      created_at: '2026-01-15T00:00:00', finished_at: '2026-01-15T00:00:01', full_text: 'Total 6,500', pages: [],
    })
    server.on(/\/api\/v1\/analysis\/jobs\/1\/result$/, 'GET', 200, {
      id: 1, status: 'completed', doc_type: 'receipt', doc_type_candidates: ['receipt'],
      extracted: { total_amount: '6501' }, evidence: { total_amount: { raw: 'Total 6,500' } },
      warnings: [], needs_review: true, review_reason: '금액 확인 필요', input_tokens: 10, output_tokens: 5,
      cost_krw: 0, cost_estimated: false, is_real_llm: false,
    })
    server.on(/\/api\/v1\/accounts$/, 'GET', 200, [
      { id: 1, name: '생활비', type: 'bank', initial_balance: '1000000', balance: '1000000', is_active: true, created_at: '2026-01-01' },
    ])
    server.on(/\/api\/v1\/categories$/, 'GET', 200, [
      { id: 1, name: '식비', type: 'expense', is_system: false, is_active: true },
    ])
  })
  afterEach(() => server.restore())

  it('AI가 잘못 추출한 6,501원을 원문 근거를 보고 6,500원으로 수정해 PATCH한다', async () => {
    server.on(/\/api\/v1\/reviews\/1$/, 'PATCH', 200, (body: unknown) => {
      const req = body as { edits: Record<string, unknown>; version: number; reason?: string }
      return {
        ...reviewJob(),
        version: 4,
        status: 'needs_edit',
        edited_data: { ...reviewJob().edited_data, ...req.edits },
        edit_history: [{ field: 'amount', before: '6501', after: req.edits.amount, user_id: 1, at: '2026-01-15T01:00:00', reason: req.reason }],
      }
    })
    renderCenter()
    expect(await screen.findByText('검토 #1 — 개인 수입·지출')).toBeInTheDocument()
    expect(screen.getAllByText('6501').length).toBeGreaterThan(0)

    const amount = screen.getByLabelText('금액')
    fireEvent.change(amount, { target: { value: '6500' } })
    fireEvent.change(screen.getByLabelText('수정 사유'), { target: { value: '원문 영수증 확인' } })
    await userEvent.click(screen.getByRole('button', { name: '수정 저장' }))

    await waitFor(() => expect(server.count('/api/v1/reviews/1', 'PATCH')).toBe(1))
    const patch = server.calls.find((c) => c.method === 'PATCH' && c.url.includes('/api/v1/reviews/1'))
    expect(patch?.body).toMatchObject({
      version: 3,
      reason: '원문 영수증 확인',
      edits: { amount: '6500' },
    })
  })

  it('승인 확인 전에는 승인 API를 호출하지 않고 등록 버튼은 승인 상태가 아니면 비활성이다', async () => {
    renderCenter()
    expect(await screen.findByText('검토 #1 — 개인 수입·지출')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '실제 업무 등록' })).toBeDisabled()

    await userEvent.click(screen.getByRole('button', { name: '승인(등록 아님)' }))
    expect(await screen.findByText('현재 수정 데이터를 승인하시겠습니까? 승인만으로는 실제 업무에 반영되지 않으며, 이후 별도 등록 확인이 필요합니다.')).toBeInTheDocument()
    expect(server.count('/api/v1/reviews/1/approve', 'POST')).toBe(0)
  })
})

describe('invalidateKeysForTarget', () => {
  it('실제 화면 캐시 키 접두사와 홈 워크스페이스 키를 사용한다', () => {
    expect(invalidateKeysForTarget('b2c_transaction', 7)).toEqual([
      ['personal-transactions'], ['personal-accounts'], ['personal-analytics'], ['7'],
    ])
    expect(invalidateKeysForTarget('b2c_document', 7)).toEqual([['personal-documents'], ['7']])
    expect(invalidateKeysForTarget('b2b_purchase_receipt_candidate', 7)).toEqual([
      ['purchases'], ['inventory'], ['products'], ['7'],
    ])
  })
})
