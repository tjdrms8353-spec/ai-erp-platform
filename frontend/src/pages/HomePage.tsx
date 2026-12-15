/** 유형별 홈 — PERSONAL: 개인 생활 관리, SOLE_PROPRIETOR/COMPANY: 기업 업무 관리. */
import { useQuery } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'

import { listInventory, listPendingPurchases, listReceivables, listSales } from '@/api/b2b'
import { getBalanceSummary, listDocuments, listSchedules, listTodos, recentTransactions } from '@/api/personal'
import { Card, EmptyState, ErrorState, PageHeader, Spinner } from '@/components/ui'
import { formatDate, formatDateTime, formatKRW, formatQty } from '@/lib/format'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'

export function HomePage() {
  const { current } = useCurrentWorkspace()
  if (!current) return null
  return current.type === 'PERSONAL' ? <PersonalHome wsId={current.id} /> : <BusinessHome wsId={current.id} />
}

function useWsQuery<T>(key: string[], wsId: number, fn: () => Promise<T>) {
  return useQuery({ queryKey: [String(wsId), ...key], queryFn: fn })
}

/* ---------- 개인 홈 ---------- */


/** 처음 사용하기 안내 카드 — 데이터가 비어있을 때 표시, 닫으면 localStorage에 기록.
 * 과도한 팝업 대신 화면 상단의 얇은 카드로 제공한다. */
function OnboardingCard({ type }: { type: string }) {
  const key = `onboarding-dismissed-${type}`
  const [dismissed, setDismissed] = useState(() => localStorage.getItem(key) === '1')
  if (dismissed) return null
  const close = () => {
    localStorage.setItem(key, '1')
    setDismissed(true)
  }
  const steps = type === 'PERSONAL'
    ? ['계좌 메뉴에서 첫 계좌를 등록하세요', '수입·지출을 등록하면 분석에서 흐름을 확인할 수 있습니다', 'AI 비서에게 “이번 달 수입 지출 알려줘”라고 물어보세요']
    : ['거래처 메뉴에서 첫 거래처를 등록하세요', '상품을 등록하고 매입·매출을 기록하세요', 'AI 비서에게 “현재 미수금은 얼마야?”라고 물어보세요', '문서 메뉴에서 영수증 OCR을 체험해 보세요']
  return (
    <div className="mb-4 rounded-xl border border-blue-200 bg-blue-50 p-4">
      <div className="flex items-start justify-between">
        <div>
          <p className="text-sm font-semibold text-blue-800">처음 사용하기 — 이렇게 시작해 보세요</p>
          <ol className="mt-2 list-decimal space-y-1 pl-5 text-xs text-blue-900">
            {steps.map((s) => <li key={s}>{s}</li>)}
          </ol>
          <Link to="/guide" className="mt-2 inline-block text-xs font-medium text-blue-600 hover:underline">
            사용자 가이드에서 자세히 보기 →
          </Link>
        </div>
        <button type="button" onClick={close} aria-label="안내 닫기" className="rounded p-1 text-blue-400 hover:bg-blue-100 hover:text-blue-600">
          ✕
        </button>
      </div>
    </div>
  )
}

function PersonalHome({ wsId }: { wsId: number }) {
  const balance = useWsQuery(['accounts', 'balance-summary'], wsId, getBalanceSummary)
  const recent = useWsQuery(['transactions', 'recent'], wsId, () => recentTransactions(5))
  const todos = useWsQuery(['todos', 'pending'], wsId, () => listTodos('pending', 5))
  const [today, week] = useMemo(() => {
    const t = new Date().toISOString().slice(0, 10)
    const w = new Date(Date.now() + 7 * 86400e3).toISOString().slice(0, 10)
    return [t, w]
  }, [])
  const schedules = useWsQuery(['schedules', 'upcoming'], wsId, () => listSchedules(today, week, 5))
  const doneTodos = useWsQuery(['todos', 'done-count'], wsId, () => listTodos('done', 1))
  const documents = useWsQuery(['documents', 'recent'], wsId, () => listDocuments({ size: 5 }))

  const byType = balance.data?.by_type ?? {}
  const asset = balance.data?.asset_total

  return (
    <>
      <OnboardingCard type="PERSONAL" />
      <PageHeader title="개인 홈" description="계좌 잔액과 최근 수입·지출, 할 일과 일정을 한눈에 봅니다." />

      {/* 잔액 요약 */}
      <div className="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <p className="text-xs text-slate-500">자산 합계 (현금+은행)</p>
          {balance.isLoading ? <Spinner /> : (
            <p className="mt-1 text-2xl font-bold text-slate-800">{formatKRW(asset)}</p>
          )}
        </Card>
        {(['cash', 'bank', 'card'] as const).map((t) => (
          <Card key={t}>
            <p className="text-xs text-slate-500">
              {t === 'cash' ? '현금' : t === 'bank' ? '은행 계좌' : '카드 (부채)'}
            </p>
            <p className={`mt-1 text-2xl font-bold ${t === 'card' ? 'text-red-600' : 'text-slate-800'}`}>
              {t === 'card' ? formatKRW(String(Math.abs(Number(byType[t] ?? 0)))) : formatKRW(byType[t])}
            </p>
          </Card>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {/* 최근 거래 */}
        <Card>
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-800">최근 수입·지출</h3>
            <Link to="/app/transactions" className="text-xs text-blue-600 hover:underline">전체 보기</Link>
          </div>
          {recent.isLoading ? <Spinner /> : recent.isError ? <ErrorState error={recent.error} /> : (
            !recent.data?.length ? <EmptyState message="거래 내역이 없습니다." /> : (
              <ul className="divide-y divide-slate-100">
                {recent.data.map((t) => (
                  <li key={t.id} className="flex items-center justify-between py-2 text-sm">
                    <div className="min-w-0">
                      <p className="truncate text-slate-700">{t.category_name ?? '미분류'} · {t.memo ?? t.account_name}</p>
                      <p className="text-xs text-slate-400">{formatDate(t.txn_date)}</p>
                    </div>
                    <span className={`font-medium ${t.type === 'income' ? 'text-blue-600' : 'text-red-600'}`}>
                      {t.type === 'income' ? '+' : '-'}{formatKRW(t.amount)}
                    </span>
                  </li>
                ))}
              </ul>
            )
          )}
        </Card>

        {/* 미완료 할 일 */}
        <Card>
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-800">미완료 할 일{doneTodos.data ? ` (완료 ${doneTodos.data.total}건)` : ''}</h3>
            <Link to="/app/todos" className="text-xs text-blue-600 hover:underline">전체 보기</Link>
          </div>
          {todos.isLoading ? <Spinner /> : todos.isError ? <ErrorState error={todos.error} /> : (
            !todos.data?.items.length ? <EmptyState message="미완료 할 일이 없습니다." /> : (
              <ul className="divide-y divide-slate-100">
                {todos.data.items.map((t) => (
                  <li key={t.id} className="flex items-center justify-between py-2 text-sm">
                    <span className="truncate text-slate-700">{t.title}</span>
                    <span className={`text-xs ${t.due_date && t.due_date < today ? 'font-medium text-red-500' : 'text-slate-400'}`}>
                      {t.due_date ? `~${formatDate(t.due_date)}` : ''}{t.due_date && t.due_date < today ? ' 기한 지남' : ''}
                    </span>
                  </li>
                ))}
              </ul>
            )
          )}
        </Card>

        {/* 이번 주 일정 */}
        <Card className="lg:col-span-2">
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-800">이번 주 일정</h3>
            <Link to="/app/schedules" className="text-xs text-blue-600 hover:underline">전체 보기</Link>
          </div>
          {schedules.isLoading ? <Spinner /> : schedules.isError ? <ErrorState error={schedules.error} /> : (
            !schedules.data?.items.length ? <EmptyState message="예정된 일정이 없습니다." /> : (
              <ul className="grid gap-2 sm:grid-cols-2">
                {schedules.data.items.map((s) => (
                  <li key={s.id} className="rounded-lg border border-slate-100 px-3 py-2 text-sm">
                    <p className="truncate text-slate-700">{s.title}</p>
                    <p className="text-xs text-slate-400">
                      {s.all_day ? formatDate(s.start_at) + ' 종일' : formatDateTime(s.start_at)}
                    </p>
                  </li>
                ))}
              </ul>
            )
          )}
        </Card>

        {/* 최근 문서 */}
        <Card>
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-800">최근 문서</h3>
            <Link to="/app/documents" className="text-xs text-blue-600 hover:underline">전체 보기</Link>
          </div>
          {documents.isLoading ? <Spinner /> : documents.isError ? <ErrorState error={documents.error} /> : (
            !documents.data?.items.length ? <EmptyState message="등록된 문서가 없습니다." /> : (
              <ul className="divide-y divide-slate-100">
                {documents.data.items.map((d) => (
                  <li key={d.id} className="flex items-center justify-between py-2 text-sm">
                    <span className="truncate text-slate-700">{d.title}</span>
                    <span className="text-xs text-slate-400">{d.doc_category ?? '미분류'}</span>
                  </li>
                ))}
              </ul>
            )
          )}
        </Card>
      </div>
    </>
  )
}

/* ---------- 기업 홈 ---------- */

const SALE_STATUS: Record<string, { label: string; cls: string }> = {
  issued: { label: '발행', cls: 'bg-blue-50 text-blue-700' },
  partially_paid: { label: '부분 수금', cls: 'bg-amber-50 text-amber-700' },
  paid: { label: '수금 완료', cls: 'bg-emerald-50 text-emerald-700' },
  cancelled: { label: '취소', cls: 'bg-slate-100 text-slate-500' },
}

function BusinessHome({ wsId }: { wsId: number }) {
  const receivables = useWsQuery(['sales', 'receivables'], wsId, () => listReceivables({ size: 5 }))
  const sales = useWsQuery(['sales', 'recent'], wsId, () => listSales({ size: 5 }))
  const inventory = useWsQuery(['inventory'], wsId, listInventory)
  const pending = useWsQuery(['purchases', 'pending'], wsId, () => listPendingPurchases(5))

  const receivableTotal = (receivables.data?.items ?? []).reduce((s, r) => s + Number(r.receivable_amount), 0)
  const salesTotal = (sales.data?.items ?? []).filter((s) => s.status !== 'cancelled')
    .reduce((s, x) => s + Number(x.total_amount), 0)
  const lowStock = (inventory.data ?? []).filter((i) => Number(i.quantity) <= 10)

  return (
    <>
      <OnboardingCard type="BIZ" />
      <PageHeader title="업무 홈" description="매출·미수금·재고·발주 현황을 한눈에 봅니다." />

      <div className="mb-4 grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <p className="text-xs text-slate-500">미수금 합계</p>
          {receivables.isLoading ? <Spinner /> : (
            <p className="mt-1 text-2xl font-bold text-amber-600">{formatKRW(receivableTotal)}</p>
          )}
        </Card>
        <Card>
          <p className="text-xs text-slate-500">최근 매출 합계</p>
          {sales.isLoading ? <Spinner /> : (
            <p className="mt-1 text-2xl font-bold text-slate-800">{formatKRW(salesTotal)}</p>
          )}
        </Card>
        <Card>
          <p className="text-xs text-slate-500">등록 상품 수</p>
          {inventory.isLoading ? <Spinner /> : (
            <p className="mt-1 text-2xl font-bold text-slate-800">{(inventory.data ?? []).length}</p>
          )}
        </Card>
        <Card>
          <p className="text-xs text-slate-500">진행 중 발주</p>
          {pending.isLoading ? <Spinner /> : (
            <p className="mt-1 text-2xl font-bold text-slate-800">{pending.data?.total ?? 0}건</p>
          )}
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        {/* 미수금 */}
        <Card>
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-800">미수금 현황</h3>
            <Link to="/app/receivables" className="text-xs text-blue-600 hover:underline">전체 보기</Link>
          </div>
          {receivables.isLoading ? <Spinner /> : receivables.isError ? <ErrorState error={receivables.error} /> : (
            !receivables.data?.items.length ? <EmptyState message="미수금이 없습니다." /> : (
              <ul className="divide-y divide-slate-100">
                {receivables.data.items.map((r) => (
                  <li key={r.sale_id} className="flex items-center justify-between py-2 text-sm">
                    <div className="min-w-0">
                      <p className="truncate text-slate-700">{r.customer_name ?? r.doc_no}</p>
                      <p className="text-xs text-slate-400">{formatDate(r.due_date)}</p>
                    </div>
                    <span className="font-medium text-amber-600">{formatKRW(r.receivable_amount)}</span>
                  </li>
                ))}
              </ul>
            )
          )}
        </Card>

        {/* 최근 매출 */}
        <Card>
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-800">최근 매출</h3>
            <Link to="/app/sales" className="text-xs text-blue-600 hover:underline">전체 보기</Link>
          </div>
          {sales.isLoading ? <Spinner /> : sales.isError ? <ErrorState error={sales.error} /> : (
            !sales.data?.items.length ? <EmptyState message="매출 내역이 없습니다." /> : (
              <ul className="divide-y divide-slate-100">
                {sales.data.items.map((s) => (
                  <li key={s.id} className="flex items-center justify-between py-2 text-sm">
                    <div className="min-w-0">
                      <p className="truncate text-slate-700">{s.customer_name ?? s.doc_no}</p>
                      <p className="text-xs text-slate-400">{s.doc_no} · {formatDate(s.issue_date)}</p>
                    </div>
                    <div className="flex items-center gap-2">
                      <span className={`rounded-full px-2 py-0.5 text-[10px] font-medium ${SALE_STATUS[s.status]?.cls}`}>
                        {SALE_STATUS[s.status]?.label ?? s.status}
                      </span>
                      <span className="font-medium text-slate-800">{formatKRW(s.total_amount)}</span>
                    </div>
                  </li>
                ))}
              </ul>
            )
          )}
        </Card>

        {/* 재고 부족 */}
        <Card>
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-800">재고 주의 (10 이하)</h3>
            <Link to="/app/inventory" className="text-xs text-blue-600 hover:underline">전체 보기</Link>
          </div>
          {inventory.isLoading ? <Spinner /> : inventory.isError ? <ErrorState error={inventory.error} /> : (
            !lowStock.length ? <EmptyState message="재고 부족 상품이 없습니다." /> : (
              <ul className="divide-y divide-slate-100">
                {lowStock.slice(0, 5).map((i) => (
                  <li key={i.product_id + i.location} className="flex items-center justify-between py-2 text-sm">
                    <span className="truncate text-slate-700">{i.product_name} <span className="text-xs text-slate-400">{i.sku}</span></span>
                    <span className="font-medium text-red-600">{formatQty(i.quantity)}</span>
                  </li>
                ))}
              </ul>
            )
          )}
        </Card>

        {/* 입고 대기 발주 */}
        <Card>
          <div className="mb-3 flex items-center justify-between">
            <h3 className="text-sm font-semibold text-slate-800">입고 대기 발주</h3>
            <Link to="/app/purchases" className="text-xs text-blue-600 hover:underline">전체 보기</Link>
          </div>
          {pending.isLoading ? <Spinner /> : pending.isError ? <ErrorState error={pending.error} /> : (
            !pending.data?.items.length ? <EmptyState message="입고 대기 중인 발주가 없습니다." /> : (
              <ul className="divide-y divide-slate-100">
                {pending.data.items.map((p) => (
                  <li key={p.id} className="flex items-center justify-between py-2 text-sm">
                    <div className="min-w-0">
                      <p className="truncate text-slate-700">{p.supplier_name ?? p.doc_no}</p>
                      <p className="text-xs text-slate-400">{p.doc_no} · 예정 {formatDate(p.expected_date)}</p>
                    </div>
                    <span className="font-medium text-slate-800">{formatKRW(p.total_amount)}</span>
                  </li>
                ))}
              </ul>
            )
          )}
        </Card>
      </div>
    </>
  )
}
