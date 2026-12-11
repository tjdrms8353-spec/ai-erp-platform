/** ToolResultView 테스트 — 조회 결과 시각화가 서버 데이터만으로 렌더링되는지 검증 */
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { describe, expect, it } from 'vitest'

import type { ToolResultEnvelope } from '@/api/assistant'
import ToolResultView from '@/components/ToolResultView'

function envelope(data: Record<string, unknown>, over: Partial<ToolResultEnvelope> = {}): ToolResultEnvelope {
  return {
    tool_code: 'b2b_sales_overview',
    domain: 'b2b',
    period: { from_date: '2026-12-01', to_date: '2026-12-31' },
    queried_at: '2026-12-09T01:00:00',
    filters: {},
    currency: 'KRW',
    data,
    aggregation_basis: '테스트 집계 기준',
    total_count: 3,
    returned_count: 3,
    limited: false,
    empty: false,
    source_links: [{ label: '매출 관리', path: '/app/sales' }],
    ...over,
  }
}

function renderView(env: ToolResultEnvelope) {
  return render(
    <MemoryRouter>
      <ToolResultView envelope={env} />
    </MemoryRouter>,
  )
}

describe('ToolResultView', () => {
  it('매출 현황 — 지표 카드와 거래처별 차트·상태별 집계를 표시한다', () => {
    renderView(envelope({
      confirmed_sales: { count: 2, total_amount: 1500000 },
      quote: { count: 1, total_amount: 500000 },
      status_summary: { issued: { count: 2, total_amount: 1500000 } },
      monthly_trend: [
        { month: '2026-11', count: 1, total_amount: 700000 },
        { month: '2026-12', count: 2, total_amount: 1500000 },
      ],
      by_customer: [
        { customer_id: 1, customer_name: 'ABC상사', total_amount: 1000000, count: 1 },
        { customer_id: 2, customer_name: 'XYZ전자', total_amount: 500000, count: 1 },
      ],
      sales: [{ id: 1, doc_no: 'S-1', issue_date: '2026-12-01', status: 'issued', total_amount: 1000000 }],
    }))
    // 지표 카드
    expect(screen.getByText('확정 매출')).toBeInTheDocument()
    expect(screen.getAllByText('1,500,000원').length).toBeGreaterThan(0)
    // 차트 섹션(거래처별 비교)
    expect(screen.getByText('거래처별 비교')).toBeInTheDocument()
    expect(screen.getAllByText('ABC상사').length).toBeGreaterThan(0)
    // 추이 차트 섹션
    expect(screen.getByText('기간별 추이')).toBeInTheDocument()
    // 상태별 집계
    expect(screen.getByText('상태별 집계')).toBeInTheDocument()
    // 출처 링크
    expect(screen.getByText('매출 관리에서 확인 →')).toBeInTheDocument()
    // 원본 JSON은 접혀 있음(개발용)
    expect(screen.getByText('개발용 상세 보기(원본 JSON)')).toBeInTheDocument()
  })

  it('개인 수입지출 요약 — 수입/지출/순수입 카드를 표시한다', () => {
    renderView(envelope({
      income_total: 2000000,
      expense_total: 800000,
      net_income: 1200000,
      monthly_trend: [
        { month: '2026-11', income: 1500000, expense: 900000 },
        { month: '2026-12', income: 2000000, expense: 800000 },
      ],
    }, { tool_code: 'b2c_finance_summary' }))
    expect(screen.getByText('수입 합계')).toBeInTheDocument()
    expect(screen.getAllByText('2,000,000원').length).toBeGreaterThan(0)
    expect(screen.getByText('지출 합계')).toBeInTheDocument()
    expect(screen.getByText('수입-지출')).toBeInTheDocument()
  })

  it('데이터 없음 상태를 표시한다', () => {
    renderView(envelope({}, { empty: true, total_count: 0, returned_count: 0 }))
    expect(screen.getByText(/조회 조건에 해당하는 데이터가 없습니다/)).toBeInTheDocument()
  })

  it('결과 제한 안내를 표시한다', () => {
    renderView(envelope({ transactions: [{ id: 1, amount: 5000 }] }, { limited: true, total_count: 100, returned_count: 20 }))
    expect(screen.getByText(/결과가 많아/)).toBeInTheDocument()
  })

  it('조회 기간과 집계 기준을 표시한다', () => {
    renderView(envelope({ total_amount: 100 }))
    expect(screen.getByText(/조회 기간: 2026-12-01 ~ 2026-12-31/)).toBeInTheDocument()
    expect(screen.getByText(/집계 기준: 테스트 집계 기준/)).toBeInTheDocument()
  })

  it('일정·할 일은 표로 표시한다', () => {
    renderView(envelope({
      today_schedules: [{ id: 1, title: '팀 회의', start_at: '2026-12-09T14:00:00', all_day: false }],
      pending_todos: [
        { id: 1, title: '보고서 작성', due_date: '2026-12-10', status: 'pending', priority: 'high' },
        { id: 2, title: '청구서 확인', due_date: null, status: 'pending', priority: 'low' },
      ],
    }, { tool_code: 'b2c_schedule_todo_overview' }))
    expect(screen.getByText('오늘 일정')).toBeInTheDocument()
    expect(screen.getByText('팀 회의')).toBeInTheDocument()
    expect(screen.getByText('미완료 할 일')).toBeInTheDocument()
    expect(screen.getByText('보고서 작성')).toBeInTheDocument()
  })
})
