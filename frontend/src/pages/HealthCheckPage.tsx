import { useQuery } from '@tanstack/react-query'
import { getDbHealth, getHealth } from '@/api/health'

function StatusBadge({ ok, label }: { ok: boolean; label: string }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-xs font-medium ${
        ok ? 'bg-green-100 text-green-700' : 'bg-red-100 text-red-700'
      }`}
    >
      {ok ? '정상' : '오류'}
      <span className="text-slate-500">{label}</span>
    </span>
  )
}

/** 백엔드/DB 연결 상태 확인 화면 (개발용). */
export function HealthCheckPage() {
  const app = useQuery({ queryKey: ['health'], queryFn: getHealth, retry: 1, refetchInterval: 10000 })
  const db = useQuery({ queryKey: ['health-db'], queryFn: getDbHealth, retry: 1, refetchInterval: 10000 })

  return (
    <div className="min-h-screen bg-slate-50 p-8">
      <div className="mx-auto max-w-xl rounded-xl border bg-white p-6 shadow-sm">
        <h1 className="text-xl font-semibold text-slate-800">AI ERP Platform</h1>
        <p className="mt-1 text-sm text-slate-500">서버 상태 확인 (개발용 화면)</p>

        <div className="mt-6 space-y-3">
          <div className="flex items-center justify-between rounded-lg border p-4">
            <div>
              <p className="font-medium text-slate-800">백엔드 서버</p>
              <p className="text-xs text-slate-500">애플리케이션 실행 상태</p>
            </div>
            {app.isLoading ? (
              <span className="text-sm text-slate-400">확인 중...</span>
            ) : app.isError ? (
              <StatusBadge ok={false} label="연결 실패" />
            ) : (
              <StatusBadge ok={app.data?.status === 'ok'} label="API 응답" />
            )}
          </div>

          <div className="flex items-center justify-between rounded-lg border p-4">
            <div>
              <p className="font-medium text-slate-800">데이터베이스</p>
              <p className="text-xs text-slate-500">
                {db.data?.db_kind === 'mysql' ? 'TiDB/MySQL' : 'SQLite (개발)'} — SELECT 1
              </p>
            </div>
            {db.isLoading ? (
              <span className="text-sm text-slate-400">확인 중...</span>
            ) : db.isError ? (
              <StatusBadge ok={false} label="확인 실패" />
            ) : (
              <StatusBadge ok={db.data?.db === 'connected'} label={db.data?.db ?? ''} />
            )}
          </div>
        </div>

        {app.data && (
          <pre className="mt-4 rounded-lg bg-slate-100 p-3 text-xs text-slate-600">
            {JSON.stringify({ app: app.data, db: db.data }, null, 2)}
          </pre>
        )}
      </div>
    </div>
  )
}
