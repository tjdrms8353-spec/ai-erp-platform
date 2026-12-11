/** 소비 분석 — 서버 집계 API 기반. 기간 요약·월별 추이·카테고리별 지출·최근 거래. 차트는 CSS 막대로 구현(의존성 추가 없음) */
import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'

import {
  analyticsByCategory, analyticsMonthly, analyticsSummary, balanceSummary, recentTransactions,
} from '@/api/personal'
import { ErrorState, Input, Spinner } from '@/components/ui'
import { formatDate, formatKRW } from '@/lib/format'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'

type Preset = 'this-month' | 'last-month' | 'custom'

function monthRange(offset: number): [string, string] {
  const now = new Date()
  const start = new Date(now.getFullYear(), now.getMonth() + offset, 1)
  const end = new Date(now.getFullYear(), now.getMonth() + offset + 1, 0)
  const fmt = (d: Date) => d.toISOString().slice(0, 10)
  return [fmt(start), fmt(end)]
}

export default function AnalyticsPage() {
  const { current } = useCurrentWorkspace()
  const wsId = current?.id

  const [preset, setPreset] = useState<Preset>('this-month')
  const [customFrom, setCustomFrom] = useState('')
  const [customTo, setCustomTo] = useState('')

  const [from, to] = useMemo<[string, string]>(() => {
    if (preset === 'this-month') return monthRange(0)
    if (preset === 'last-month') return monthRange(-1)
    return [customFrom, customTo]
  }, [preset, customFrom, customTo])

  const ready = !!wsId && !!from && !!to

  const summaryQuery = useQuery({
    queryKey: ['personal-analytics', wsId, 'summary', from, to],
    queryFn: () => analyticsSummary(from, to),
    enabled: ready,
  })
  const monthlyQuery = useQuery({
    queryKey: ['personal-analytics', wsId, 'monthly'],
    queryFn: () => analyticsMonthly(6),
    enabled: !!wsId,
  })
  const categoryQuery = useQuery({
    queryKey: ['personal-analytics', wsId, 'by-category', from, to],
    queryFn: () => analyticsByCategory(from, to, 'expense'),
    enabled: ready,
  })
  const balanceQuery = useQuery({
    queryKey: ['personal-accounts', wsId, 'balance-summary'],
    queryFn: balanceSummary,
    enabled: !!wsId,
  })
  const recentQuery = useQuery({
    queryKey: ['personal-analytics', wsId, 'recent'],
    queryFn: () => recentTransactions(8),
    enabled: !!wsId,
  })

  const maxMonthly = useMemo(() => {
    const items = monthlyQuery.data ?? []
    return Math.max(1, ...items.map((m) => Math.max(Number(m.income), Number(m.expense))))
  }, [monthlyQuery.data])

  const summary = summaryQuery.data

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold text-slate-800">소비 분석</h1>
        <p className="mt-1 text-sm text-slate-500">기간별 수입·지출과 카테고리별 소비를 분석합니다</p>
      </div>

      {/* 기간 선택 */}
      <div className="flex flex-wrap items-center gap-2">
        {([['this-month', '이번 달'], ['last-month', '지난달'], ['custom', '직접 선택']] as const).map(([key, label]) => (
          <button
            key={key}
            type="button"
            onClick={() => setPreset(key)}
            className={`rounded-lg border px-3 py-1.5 text-sm transition-colors ${
              preset === key ? 'border-blue-500 bg-blue-50 text-blue-700' : 'border-slate-200 text-slate-500'
            }`}
          >
            {label}
          </button>
        ))}
        {preset === 'custom' && (
          <>
            <Input type="date" value={customFrom} onChange={(e) => setCustomFrom(e.target.value)} className="w-36" />
            <span className="text-slate-400">~</span>
            <Input type="date" value={customTo} onChange={(e) => setCustomTo(e.target.value)} className="w-36" />
          </>
        )}
      </div>

      {/* 핵심 지표 */}
      {summaryQuery.isLoading && <Spinner />}
      {summaryQuery.isError && <ErrorState error={summaryQuery.error} onRetry={() => summaryQuery.refetch()} />}
      {summary && (
        <div className="grid grid-cols-2 gap-3 sm:grid-cols-5">
          <div className="rounded-lg border border-slate-200 bg-white p-3">
            <div className="text-xs text-slate-500">총수입</div>
            <div className="mt-1 text-lg font-bold text-emerald-600">{formatKRW(summary.income_total)}</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-3">
            <div className="text-xs text-slate-500">총지출</div>
            <div className="mt-1 text-lg font-bold text-red-600">{formatKRW(summary.expense_total)}</div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-3">
            <div className="text-xs text-slate-500">순수입</div>
            <div className={`mt-1 text-lg font-bold ${Number(summary.net_income) >= 0 ? 'text-slate-800' : 'text-red-600'}`}>
              {formatKRW(summary.net_income)}
            </div>
          </div>
          <div className="rounded-lg border border-slate-200 bg-white p-3">
            <div className="text-xs text-slate-500">전체 자산</div>
            <div className="mt-1 text-lg font-semibold text-slate-700">
              {balanceQuery.data ? formatKRW(balanceQuery.data.asset_total) : '…'}
            </div>
          </div>
          <div className="rounded-lg border border-amber-200 bg-amber-50 p-3">
            <div className="text-xs text-amber-600">카드 사용액</div>
            <div className="mt-1 text-lg font-semibold text-amber-700">
              {balanceQuery.data ? formatKRW(String(Math.abs(Number(balanceQuery.data.card_balance_total)))) : '…'}
            </div>
          </div>
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        {/* 월별 수입·지출 추이 — CSS 막대 차트 */}
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <h2 className="mb-3 text-sm font-semibold text-slate-700">월별 수입·지출 (최근 6개월)</h2>
          {monthlyQuery.isLoading && <Spinner />}
          {monthlyQuery.data && monthlyQuery.data.length === 0 && (
            <p className="py-6 text-center text-sm text-slate-400">데이터가 없습니다</p>
          )}
          {monthlyQuery.data && monthlyQuery.data.length > 0 && (
            <div className="space-y-2">
              {monthlyQuery.data.map((m) => (
                <div key={m.month} className="space-y-1">
                  <div className="flex justify-between text-xs text-slate-500">
                    <span>{m.month}</span>
                    <span>순수입 {formatKRW(Number(m.income) - Number(m.expense))}</span>
                  </div>
                  <div className="flex h-3 items-center gap-1">
                    <div className="h-3 rounded-sm bg-emerald-400" style={{ width: `${(Number(m.income) / maxMonthly) * 50}%` }}
                      title={`수입 ${formatKRW(m.income)}`} />
                    <div className="h-3 rounded-sm bg-red-400" style={{ width: `${(Number(m.expense) / maxMonthly) * 50}%` }}
                      title={`지출 ${formatKRW(m.expense)}`} />
                  </div>
                </div>
              ))}
              <div className="flex gap-4 pt-1 text-xs text-slate-500">
                <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-sm bg-emerald-400" />수입</span>
                <span className="flex items-center gap-1"><span className="inline-block h-2 w-2 rounded-sm bg-red-400" />지출</span>
              </div>
            </div>
          )}
        </div>

        {/* 카테고리별 지출 */}
        <div className="rounded-lg border border-slate-200 bg-white p-4">
          <h2 className="mb-3 text-sm font-semibold text-slate-700">카테고리별 지출 (선택 기간)</h2>
          {categoryQuery.isLoading && <Spinner />}
          {categoryQuery.data && categoryQuery.data.length === 0 && (
            <p className="py-6 text-center text-sm text-slate-400">선택 기간에 지출 데이터가 없습니다</p>
          )}
          {categoryQuery.data && categoryQuery.data.length > 0 && (
            <div className="space-y-2">
              {categoryQuery.data.map((c, i) => (
                <div key={c.category_id ?? 'none'} className="space-y-1">
                  <div className="flex justify-between text-xs">
                    <span className="text-slate-700">{c.category_name}</span>
                    <span className="text-slate-500">{formatKRW(c.total)} ({Math.round(c.ratio * 100)}%)</span>
                  </div>
                  <div className="h-2.5 w-full rounded bg-slate-100">
                    <div
                      className={`h-2.5 rounded ${['bg-blue-400', 'bg-emerald-400', 'bg-amber-400', 'bg-rose-400', 'bg-violet-400', 'bg-cyan-400'][i % 6]}`}
                      style={{ width: `${Math.max(2, c.ratio * 100)}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* 최근 거래 */}
      <div className="rounded-lg border border-slate-200 bg-white p-4">
        <h2 className="mb-3 text-sm font-semibold text-slate-700">최근 거래</h2>
        {recentQuery.isLoading && <Spinner />}
        {recentQuery.data && recentQuery.data.length === 0 && (
          <p className="py-4 text-center text-sm text-slate-400">거래 내역이 없습니다</p>
        )}
        {recentQuery.data && recentQuery.data.length > 0 && (
          <ul className="divide-y divide-slate-100">
            {recentQuery.data.map((t) => (
              <li key={t.id} className="flex items-center justify-between py-2 text-sm">
                <div className="flex items-center gap-3">
                  <span className="text-xs text-slate-400">{formatDate(t.txn_date)}</span>
                  <span className="text-slate-700">{t.category_name ?? t.memo ?? '-'}</span>
                  <span className="text-xs text-slate-400">{t.account_name}</span>
                </div>
                {t.type === 'income'
                  ? <span className="font-medium text-emerald-600">+{formatKRW(t.amount)}</span>
                  : <span className="font-medium text-red-600">-{formatKRW(t.amount)}</span>}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
