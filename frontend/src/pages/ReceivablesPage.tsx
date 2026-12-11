/** 미수금 관리 — 전체 합계·거래처별 집계·미수금 매출 목록. 합계는 서버 집계(by-customer) 기준 */
import { useMemo, useState } from 'react'
import { useQuery } from '@tanstack/react-query'

import { listReceivables, receivablesByCustomer, type ReceivableItem } from '@/api/b2b'
import { Button, DataTable, ErrorState, Pagination, Spinner } from '@/components/ui'
import { formatKRW } from '@/lib/format'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'

const PAGE_SIZE = 20

export default function ReceivablesPage() {
  const { current } = useCurrentWorkspace()
  const wsId = current?.id

  const [page, setPage] = useState(1)
  const [customerFilter, setCustomerFilter] = useState('')

  // 거래처별 집계 — 전체 미수금 합계는 이 집계의 합산(페이지 무관, 서버 집계)
  const summaryQuery = useQuery({
    queryKey: ['receivables', wsId, 'by-customer'],
    queryFn: receivablesByCustomer,
    enabled: !!wsId,
  })

  const listQuery = useQuery({
    queryKey: ['receivables', wsId, page],
    queryFn: () => listReceivables({ page, size: PAGE_SIZE }),
    enabled: !!wsId,
  })

  const totalReceivable = useMemo(
    () => (summaryQuery.data ?? []).reduce((sum, r) => sum + Number(r.total_receivable), 0),
    [summaryQuery.data],
  )

  const rows = useMemo(() => {
    const items = listQuery.data?.items ?? []
    if (!customerFilter) return items
    return items.filter((r) => String(r.customer_id) === customerFilter)
  }, [listQuery.data, customerFilter])

  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-xl font-bold text-slate-800">수금·미수금 관리</h1>
        <p className="mt-1 text-sm text-slate-500">미수금 현황을 확인하고 매출 상세에서 수금을 등록합니다</p>
      </div>

      {/* 전체 합계 — 서버 거래처별 집계 합산 (현재 페이지 합산 아님) */}
      <div className="rounded-xl border border-amber-200 bg-amber-50 px-5 py-4">
        <div className="text-sm text-amber-700">전체 미수금 합계</div>
        <div className="mt-1 text-2xl font-bold text-amber-800">
          {summaryQuery.isLoading ? '…' : formatKRW(totalReceivable)}
        </div>
      </div>

      {/* 거래처별 집계 */}
      {summaryQuery.data && summaryQuery.data.length > 0 && (
        <div className="flex flex-wrap gap-2">
          {summaryQuery.data.map((r) => (
            <button
              key={r.customer_id}
              type="button"
              onClick={() => setCustomerFilter(
                customerFilter === String(r.customer_id) ? '' : String(r.customer_id),
              )}
              className={`rounded-lg border px-3 py-2 text-left text-sm transition-colors ${
                customerFilter === String(r.customer_id)
                  ? 'border-amber-400 bg-amber-100'
                  : 'border-slate-200 bg-white hover:bg-slate-50'
              }`}
            >
              <div className="font-medium text-slate-700">{r.customer_name ?? `거래처 #${r.customer_id}`}</div>
              <div className="text-xs text-slate-500">{r.sale_count}건 · {formatKRW(r.total_receivable)}</div>
            </button>
          ))}
        </div>
      )}

      {customerFilter && (
        <div className="flex items-center gap-2 text-sm">
          <span className="text-slate-500">거래처 필터 적용 중</span>
          <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => setCustomerFilter('')}>필터 해제</Button>
        </div>
      )}

      {listQuery.isLoading && <Spinner />}
      {listQuery.isError && <ErrorState error={listQuery.error} onRetry={() => listQuery.refetch()} />}
      {listQuery.data && (
        <>
          <DataTable
            columns={[
              { key: 'doc_no', label: '문서 번호', render: (r: ReceivableItem) => (
                <span className="font-mono text-xs font-medium">{r.doc_no}</span>
              )},
              { key: 'customer_name', label: '거래처', render: (r: ReceivableItem) => r.customer_name ?? '-' },
              { key: 'total_amount', label: '총 매출액', className: 'text-right', render: (r: ReceivableItem) => formatKRW(r.total_amount) },
              { key: 'paid_amount', label: '누적 수금', className: 'text-right', render: (r: ReceivableItem) => formatKRW(r.paid_amount) },
              { key: 'receivable_amount', label: '잔여 미수금', className: 'text-right', render: (r: ReceivableItem) => (
                <span className="font-medium text-amber-600">{formatKRW(r.receivable_amount)}</span>
              )},
              { key: 'progress', label: '수금률', render: (r: ReceivableItem) => {
                const pct = Number(r.total_amount) > 0
                  ? Math.round((Number(r.paid_amount) / Number(r.total_amount)) * 100) : 0
                return (
                  <div className="flex items-center gap-1">
                    <div className="h-1.5 w-16 rounded bg-slate-200">
                      <div className="h-1.5 rounded bg-emerald-500" style={{ width: `${pct}%` }} />
                    </div>
                    <span className="text-xs text-slate-500">{pct}%</span>
                  </div>
                )
              }},
            ]}
            rows={rows}
            empty="미수금이 남은 매출이 없습니다"
          />
          {!customerFilter && (
            <Pagination page={page} size={PAGE_SIZE} total={listQuery.data.total} onPage={setPage} />
          )}
          <p className="text-xs text-slate-400">
            수금 등록은 매출 관리 화면의 매출 상세에서 할 수 있습니다.
          </p>
        </>
      )}
    </div>
  )
}
