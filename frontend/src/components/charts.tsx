/** 의존성 없는 SVG 차트 기본 요소 — 외부 차트 라이브러리를 추가하지 않고
 * AI 비서 조회 결과 시각화에 필요한 최소한의 막대/추이 차트를 제공한다.
 *
 * 접근성: 차트는 role="img"와 aria-label을 가지며, 같은 데이터의 표/텍스트 대체를
 * 항상 함께 제공하는 것을 원칙으로 한다(스크린리더는 대체 정보를 읽는다).
 */

export interface BarItem {
  label: string
  value: number
  hint?: string
}

function fmtCompact(v: number): string {
  const abs = Math.abs(v)
  if (abs >= 100_000_000) return `${(v / 100_000_000).toFixed(1)}억`
  if (abs >= 10_000) return `${Math.round(v / 10_000).toLocaleString('ko-KR')}만`
  return v.toLocaleString('ko-KR')
}

/** 가로 막대 차트 — 카테고리별 비교(거래처별·카테고리별 집계)에 적합.
 * 라벨이 긴 한국어 업무명을 다루므로 세로 막대보다 가로 막대를 사용한다.
 */
export function HorizontalBarChart({ items, valueFormat, ariaLabel, maxItems = 8 }: {
  items: BarItem[]
  valueFormat?: (v: number) => string
  ariaLabel: string
  maxItems?: number
}) {
  const shown = items.slice(0, maxItems)
  const max = Math.max(...shown.map((i) => Math.abs(i.value)), 1)
  const fmt = valueFormat ?? fmtCompact
  if (shown.length === 0) return null
  return (
    <div role="img" aria-label={ariaLabel} className="space-y-1.5">
      {shown.map((item, idx) => (
        <div key={`${item.label}-${idx}`} className="flex items-center gap-2 text-xs">
          <span className="w-24 shrink-0 truncate text-right text-slate-600" title={item.label}>
            {item.label}
          </span>
          <div className="relative h-4 min-w-0 flex-1 rounded bg-slate-100">
            <div
              className="absolute inset-y-0 left-0 rounded bg-blue-500/80"
              style={{ width: `${Math.max((Math.abs(item.value) / max) * 100, 1.5)}%` }}
            />
          </div>
          <span className="w-16 shrink-0 text-slate-700">{fmt(item.value)}</span>
        </div>
      ))}
      {items.length > maxItems && (
        <p className="text-[10px] text-slate-400">상위 {maxItems}개만 표시 — 전체 {items.length}개</p>
      )}
    </div>
  )
}

export interface TrendPoint {
  label: string
  values: { key: string; value: number; color?: string }[]
}

const TREND_COLORS = ['#3b82f6', '#f59e0b', '#10b981', '#8b5cf6']

/** 월별 추이 차트 — 시계열 막대 그룹. 수입/지출 또는 금액/건수처럼 1~2개 계열을 지원한다. */
export function TrendChart({ points, valueFormat, ariaLabel }: {
  points: TrendPoint[]
  valueFormat?: (v: number) => string
  ariaLabel: string
}) {
  const fmt = valueFormat ?? fmtCompact
  if (points.length === 0) return null
  const max = Math.max(...points.flatMap((p) => p.values.map((v) => Math.abs(v.value))), 1)
  const keys = [...new Set(points.flatMap((p) => p.values.map((v) => v.key)))]
  const W = Math.max(points.length * 56, 200)
  const H = 120
  const plotH = 88
  return (
    <div className="overflow-x-auto">
      <svg width={W} height={H} role="img" aria-label={ariaLabel} className="block">
        {points.map((p, i) => {
          const x0 = 8 + i * 56
          return (
            <g key={p.label}>
              {p.values.map((v, j) => {
                const h = Math.max((Math.abs(v.value) / max) * plotH, v.value === 0 ? 0 : 2)
                const color = v.color ?? TREND_COLORS[keys.indexOf(v.key) % TREND_COLORS.length]
                return (
                  <rect
                    key={v.key}
                    x={x0 + j * 18}
                    y={plotH - h + 4}
                    width={14}
                    height={h}
                    rx={2}
                    fill={color}
                  >
                    <title>{`${p.label} ${v.key}: ${fmt(v.value)}`}</title>
                  </rect>
                )
              })}
              <text x={x0 + 8} y={H - 4} fontSize={9} fill="#64748b" textAnchor="middle">
                {p.label}
              </text>
            </g>
          )
        })}
        <line x1={4} y1={plotH + 4} x2={W - 4} y2={plotH + 4} stroke="#e2e8f0" />
      </svg>
      {keys.length > 1 && (
        <div className="mt-1 flex flex-wrap gap-3 text-[10px] text-slate-500">
          {keys.map((k, i) => (
            <span key={k} className="flex items-center gap-1">
              <span className="inline-block h-2 w-2 rounded-sm" style={{ background: TREND_COLORS[i % TREND_COLORS.length] }} />
              {k}
            </span>
          ))}
        </div>
      )}
    </div>
  )
}
