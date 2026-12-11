/** 조회 결과 시각화 — AI 비서의 읽기 전용 도구 결과(envelope)를 업무 유형에 맞게 표시한다.
 *
 * 원칙:
 * - 서버가 반환한 구조화된 결과만 사용한다 — LLM이 생성한 수치는 일절 표시하지 않는다.
 * - 원본 JSON은 접이식 '개발용 상세 보기'로 분리해 일반 사용자 화면과 구분한다.
 * - 차트에는 항상 표/텍스트 대체 정보를 함께 제공한다(접근성).
 */
import type { ReactNode } from 'react'
import { Link } from 'react-router-dom'

import type { ToolResultEnvelope } from '@/api/assistant'
import { HorizontalBarChart, TrendChart, type BarItem, type TrendPoint } from '@/components/charts'
import { formatKRW, formatDateTime } from '@/lib/format'

/* ── 한국어 라벨 사전 ─────────────────────────────── */

const FIELD_LABELS: Record<string, string> = {
  id: '번호', doc_no: '문서 번호', issue_date: '발행일', order_date: '발주일', expense_date: '지출일',
  txn_date: '거래일', paid_date: '수금일', received_date: '입고일', due_date: '기한', moved_at: '이동 시각',
  created_at: '생성일', start_at: '시작', end_at: '종료',
  status: '상태', type: '유형', name: '이름', title: '제목', payee: '지출처', memo: '메모',
  total_amount: '금액', amount: '금액', paid_amount: '수금액', receivable_amount: '미수금',
  balance: '잔액', initial_balance: '기초 잔액', qty: '수량', unit_price: '단가',
  count: '건수', customer_id: '거래처', supplier_id: '공급처', account_id: '계좌',
  category_id: '분류', product_id: '상품', payment_method: '결제 수단', method: '수단',
  is_active: '활성', all_day: '종일', priority: '우선순위', customer_name: '거래처명',
  supplier_name: '공급처명', category_name: '분류명', product_name: '상품명', account_name: '계좌명',
  movement_type: '이동 유형', ref_type: '근거 유형', ref_id: '근거 번호', sale_id: '매출 번호',
  purchase_id: '발주 번호', doc_type_code: '문서 유형', target_code: '대상', ratio: '비중',
  stock_qty: '재고', safety_stock: '안전 재고', ordered_qty: '발주 수량', received_qty: '입고 수량',
  unreceived_qty: '미입고', registered_record_type: '등록 유형', registered_record_id: '등록 번호',
  items: '품목', month: '월', income: '수입', expense: '지출',
}

const STATUS_LABELS: Record<string, string> = {
  draft: '초안', quote: '견적', issued: '확정', partially_paid: '일부 수금', paid: '수금 완료',
  cancelled: '취소', ordered: '발주', partially_received: '일부 입고', received: '입고 완료',
  pending: '대기', done: '완료', income: '수입', expense: '지출',
  cash: '현금', bank: '은행', card: '카드',
}

function label(key: string): string {
  return FIELD_LABELS[key] ?? key
}

function fmtValue(key: string, value: unknown): string {
  if (value == null) return '-'
  if (typeof value === 'number') {
    if (/amount|balance|price|income|expense|total/.test(key)) return formatKRW(value)
    return value.toLocaleString('ko-KR')
  }
  if (typeof value === 'boolean') return value ? '예' : '아니오'
  const s = String(value)
  if (STATUS_LABELS[s]) return STATUS_LABELS[s]
  if (/^\d{4}-\d{2}-\d{2}T/.test(s)) return formatDateTime(s)
  return s
}

/* ── 섹션 추출 ────────────────────────────────────── */

interface Metric { label: string; value: string; hint?: string }

/** 잘 알려진 요약 수치 키 — 카드로 표시할 지표와 한국어 라벨 */
const METRIC_KEYS: Record<string, string> = {
  receivable_total: '미수금 합계', income_total: '수입 합계', expense_total: '지출 합계',
  net_income: '수입-지출', asset_total: '자산 합계(현금+은행)', card_balance_total: '카드 부채 합계',
  total_amount: '금액 합계', open_invoice_count: '미수금 문서 수', active_account_count: '활성 계좌 수',
  count: '건수', partially_paid_count: '일부 수금 문서 수',
}

/** 중첩 요약 객체 — {count, total_amount} 형태를 카드로 표시 */
const NESTED_LABELS: Record<string, string> = {
  confirmed_sales: '확정 매출', quote: '견적', cancelled: '취소',
}

function extractMetrics(data: Record<string, unknown>): Metric[] {
  const out: Metric[] = []
  for (const [key, labelText] of Object.entries(METRIC_KEYS)) {
    const v = data[key]
    if (typeof v === 'number') {
      const isMoney = /total|amount|income|expense|balance/.test(key)
      out.push({ label: labelText, value: isMoney ? formatKRW(v) : v.toLocaleString('ko-KR') })
    }
  }
  for (const [key, labelText] of Object.entries(NESTED_LABELS)) {
    const v = data[key]
    if (v && typeof v === 'object' && !Array.isArray(v)) {
      const obj = v as Record<string, unknown>
      if (typeof obj.total_amount === 'number') {
        out.push({ label: labelText, value: formatKRW(obj.total_amount), hint: `${(obj.count as number) ?? 0}건` })
      }
    }
  }
  return out
}

function isRowArray(v: unknown): v is Record<string, unknown>[] {
  return Array.isArray(v) && v.length > 0 && typeof v[0] === 'object' && v[0] !== null && !Array.isArray(v[0])
}

/** 시계열 추이 배열 감지 — month 키를 가진 배열 */
function extractTrend(arr: Record<string, unknown>[]): TrendPoint[] | null {
  if (!arr.every((r) => typeof r.month === 'string')) return null
  const keys = [...new Set(arr.flatMap((r) => Object.keys(r).filter((k) => k !== 'month' && typeof r[k] === 'number')))]
  if (keys.length === 0) return null
  return arr.map((r) => ({
    label: String(r.month).slice(5), // "2026-12" → "12"
    values: keys.map((k) => ({ key: label(k), value: Number(r[k]) || 0 })),
  }))
}

/** 카테고리 막대 배열 감지 — 이름 라벨 + 금액 수치를 가진 배열 */
function extractBars(arr: Record<string, unknown>[]): BarItem[] | null {
  const nameKeys = ['customer_name', 'supplier_name', 'category_name', 'product_name', 'account_name', 'payee', 'name', 'title']
  const amountKeys = ['total_amount', 'receivable_amount', 'amount']
  const rows: BarItem[] = []
  for (const r of arr) {
    const nk = nameKeys.find((k) => typeof r[k] === 'string')
    const ak = amountKeys.find((k) => typeof r[k] === 'number')
    if (!nk || !ak) return null
    rows.push({ label: String(r[nk]), value: Number(r[ak]) })
  }
  return rows.length >= 2 ? rows : null
}

/** 차트로 승격하지 않을 배열 키 — 표로만 표시하는 것이 적합한 섹션 */
const TABLE_ONLY_KEYS = new Set([
  'sales', 'purchases', 'expenses', 'transactions', 'accounts', 'payments', 'movements', 'products',
  'reviews', 'jobs', 'today_schedules', 'period_schedules', 'upcoming_schedules',
  'pending_todos', 'overdue_todos', 'completed_todos', 'unreceived_or_partial_items', 'recent_receipts',
  'customers', 'documents', 'items', 'low_stock_candidates',
])

const SECTION_LABELS: Record<string, string> = {
  by_customer: '거래처별 비교', by_category: '분류별 집계', by_payee: '지출처별 집계',
  categories: '카테고리별 집계', by_supplier: '공급처별 집계', monthly_trend: '기간별 추이',
  sales: '매출 내역', purchases: '매입 내역', expenses: '경비 내역', transactions: '거래 내역',
  accounts: '계좌 목록', payments: '수금 내역', movements: '재고 이동 내역', products: '상품 목록',
  customers: '거래처 목록', documents: '문서 목록', reviews: '검토 대상 문서', jobs: '처리 문서',
  today_schedules: '오늘 일정', period_schedules: '기간 일정', upcoming_schedules: '다가오는 일정',
  pending_todos: '미완료 할 일', overdue_todos: '기한 지난 할 일', completed_todos: '완료한 할 일',
  unreceived_or_partial_items: '미입고 품목', recent_receipts: '최근 입고', status_summary: '상태별 집계',
  low_stock_candidates: '재고 부족 후보', by_status: '상태별 집계', by_type: '유형별 합계',
}

/* ── 렌더링 ───────────────────────────────────────── */

function SimpleTable({ rows, maxRows = 10 }: { rows: Record<string, unknown>[]; maxRows?: number }) {
  const keys = [...new Set(rows.flatMap((r) => Object.keys(r)))].filter((k) => k !== 'items').slice(0, 7)
  if (keys.length === 0) return null
  const shown = rows.slice(0, maxRows)
  return (
    <div className="overflow-x-auto rounded-lg border border-slate-200">
      <table className="min-w-full text-xs">
        <thead>
          <tr className="bg-slate-50 text-slate-500">
            {keys.map((k) => <th key={k} className="px-2 py-1.5 text-left font-medium">{label(k)}</th>)}
          </tr>
        </thead>
        <tbody>
          {shown.map((r, i) => (
            <tr key={i} className="border-t border-slate-100">
              {keys.map((k) => (
                <td key={k} className="max-w-40 truncate px-2 py-1.5 text-slate-700" title={String(r[k] ?? '')}>
                  {fmtValue(k, r[k])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length > maxRows && (
        <p className="bg-slate-50 px-2 py-1 text-[10px] text-slate-400">
          {maxRows}건만 표시 — 전체 {rows.length}건. 전체 목록은 출처 화면에서 확인할 수 있습니다.
        </p>
      )}
    </div>
  )
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="mt-2">
      <h5 className="mb-1 text-[11px] font-semibold text-slate-500">{title}</h5>
      {children}
    </section>
  )
}

/** 도구 실행 결과 1건의 시각화 — 지표 카드·차트·표·출처를 조합한다. */
export default function ToolResultView({ envelope }: { envelope: ToolResultEnvelope }) {
  const data = (envelope.data ?? {}) as Record<string, unknown>

  if (envelope.empty) {
    return (
      <div className="mt-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-500">
        조회 조건에 해당하는 데이터가 없습니다. {envelope.aggregation_basis && `(${envelope.aggregation_basis})`}
      </div>
    )
  }

  const metrics = extractMetrics(data)
  const sections: ReactNode[] = []

  // 상태별 집계(status_summary/by_status 객체 — 도구마다 키가 다를 수 있음)
  const byStatus = data.by_status ?? data.status_summary
  if (byStatus && typeof byStatus === 'object' && !Array.isArray(byStatus)) {
    const rows = Object.entries(byStatus as Record<string, Record<string, unknown>>).map(([st, v]) => ({
      status: st, count: v.count, total_amount: v.total_amount,
    }))
    if (rows.length > 0) {
      sections.push(
        <Section key="by_status" title={SECTION_LABELS.by_status}>
          <SimpleTable rows={rows} />
        </Section>,
      )
    }
  }

  for (const [key, value] of Object.entries(data)) {
    if (!isRowArray(value)) continue
    const title = SECTION_LABELS[key] ?? label(key)
    if (key === 'monthly_trend') {
      const trend = extractTrend(value)
      if (trend && trend.length >= 2) {
        sections.push(
          <Section key={key} title={title}>
            <TrendChart points={trend} valueFormat={(v) => formatKRW(v)} ariaLabel={`${title} 차트`} />
            <SimpleTable rows={value.slice(-6)} maxRows={6} />
          </Section>,
        )
        continue
      }
    }
    if (!TABLE_ONLY_KEYS.has(key)) {
      const bars = extractBars(value)
      if (bars) {
        sections.push(
          <Section key={key} title={title}>
            <HorizontalBarChart items={bars} valueFormat={(v) => formatKRW(v)} ariaLabel={`${title} 차트`} />
            <SimpleTable rows={value.slice(0, 5)} maxRows={5} />
          </Section>,
        )
        continue
      }
    }
    sections.push(
      <Section key={key} title={title}>
        <SimpleTable rows={value} />
      </Section>,
    )
  }

  return (
    <div className="mt-2 min-w-0 rounded-xl border border-slate-200 bg-white p-3" data-testid="tool-result-view">
      {metrics.length > 0 && (
        <div className="mb-2 grid grid-cols-2 gap-2 sm:grid-cols-3">
          {metrics.map((m) => (
            <div key={m.label} className="rounded-lg bg-slate-50 px-3 py-2">
              <div className="text-[10px] text-slate-500">{m.label}</div>
              <div className="text-sm font-semibold text-slate-800">{m.value}</div>
              {m.hint && <div className="text-[10px] text-slate-400">{m.hint}</div>}
            </div>
          ))}
        </div>
      )}

      {sections}

      <div className="mt-2 space-y-0.5 text-[10px] text-slate-400">
        {envelope.aggregation_basis && <p>집계 기준: {envelope.aggregation_basis}</p>}
        {(envelope.period?.from_date || envelope.period?.to_date) && (
          <p>조회 기간: {envelope.period.from_date ?? '처음'} ~ {envelope.period.to_date ?? '현재'}</p>
        )}
        {envelope.limited && (
          <p>결과가 많아 {envelope.returned_count}건만 표시합니다(전체 {envelope.total_count}건) — 조건을 좁히거나 출처 화면을 이용해주세요.</p>
        )}
      </div>

      {envelope.source_links && envelope.source_links.length > 0 && (
        <div className="mt-2 flex flex-wrap gap-2 border-t border-slate-100 pt-2">
          {envelope.source_links.map((l) => (
            <Link key={l.path} to={l.path} className="text-xs text-blue-600 underline hover:text-blue-800">
              {l.label}에서 확인 →
            </Link>
          ))}
        </div>
      )}

      <details className="mt-2">
        <summary className="cursor-pointer text-[10px] text-slate-400 hover:text-slate-600">
          개발용 상세 보기(원본 JSON)
        </summary>
        <pre className="mt-1 max-h-48 overflow-auto rounded bg-slate-50 p-2 text-[10px] text-slate-500">
          {JSON.stringify(envelope, null, 1)}
        </pre>
      </details>
    </div>
  )
}
