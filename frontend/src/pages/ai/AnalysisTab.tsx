/** 4단계-6B — OCR·AI 분석·매핑·검토 생성의 안전한 순차 실행 화면.
 *
 * 백엔드는 OCR/LLM 실행만 비동기로 계속하고, 매핑·검토 생성까지 자동으로 이어주지 않는다.
 * 따라서 이 화면은 가짜 자동 완료를 표시하지 않고, 사용자가 시작한 후 서버 상태를 조회해
 * 다음 단계를 순차 요청한다. 새로고침 후에는 최근 작업을 다시 조회해 현재 단계부터 재개한다.
 */
import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'

import {
  getAnalysisJob, getAnalysisResult, listAnalysisJobs, requestAnalysis, retryAnalysisJob,
  type AnalysisJob, type AnalysisResult,
} from '@/api/analysis'
import { listFiles } from '@/api/files'
import { listMappingJobs, requestMapping } from '@/api/mapping'
import { getOcrJob, listOcrJobs, requestOcr, retryOcrJob, type OcrJob } from '@/api/ocr'
import { reviewsApi } from '@/api/reviews'
import { ApiError, toUserMessage } from '@/api/errors'
import { Button, Card, EmptyState, ErrorState, Select, Spinner, StatusBadge, toast } from '@/components/ui'

const ACTIVE = new Set(['pending', 'processing'])

function fmtElapsed(ms?: number | null): string {
  if (ms == null) return '-'
  if (ms < 1000) return `${ms}ms`
  return `${(ms / 1000).toFixed(1)}초`
}

function fmtLiveElapsed(createdAt?: string | null, now?: number): string {
  if (!createdAt || !now) return '-'
  const start = new Date(createdAt).getTime()
  if (!Number.isFinite(start)) return '-'
  return fmtElapsed(Math.max(0, now - start))
}

function latestByFile<T extends { id: number; uploaded_file_id: number }>(items: T[] | undefined, fileId?: number): T | undefined {
  if (!fileId || !items) return undefined
  return items.filter((x) => x.uploaded_file_id === fileId).sort((a, b) => b.id - a.id)[0]
}

/** 처리 중 작업의 실제 경과 시간 표시용 — 완료 예정 시간이나 진행률 추정은 하지 않는다. */
function useClock(active: boolean): number {
  const [now, setNow] = useState(Date.now())
  useEffect(() => {
    if (!active) return undefined
    const timer = window.setInterval(() => setNow(Date.now()), 1000)
    return () => window.clearInterval(timer)
  }, [active])
  return now
}

export default function AnalysisTab({ wsId, canWrite, onOpenReview }: {
  wsId?: number
  canWrite: boolean
  onOpenReview: (reviewId: number) => void
}) {
  const queryClient = useQueryClient()
  const [fileId, setFileId] = useState<number>()
  const [ocrId, setOcrId] = useState<number>()
  const [analysisId, setAnalysisId] = useState<number>()
  const [mappingId, setMappingId] = useState<number>()
  const [reviewId, setReviewId] = useState<number>()
  const [autoRun, setAutoRun] = useState(false)
  const [stepError, setStepError] = useState('')
  const busyRef = useRef(false)
  const generationRef = useRef(0)

  // 워크스페이스 전환/언마운트 이후 늦게 도착한 요청이 새 화면 상태를 바꾸지 못하게 세대를 올린다.
  useEffect(() => {
    generationRef.current += 1
    setFileId(undefined)
    setOcrId(undefined)
    setAnalysisId(undefined)
    setMappingId(undefined)
    setReviewId(undefined)
    setAutoRun(false)
    setStepError('')
    return () => { generationRef.current += 1 }
  }, [wsId])

  const filesQ = useQuery({
    queryKey: ['ai-analysis-files', wsId],
    queryFn: () => listFiles({ page: 1, size: 100 }),
    enabled: !!wsId,
  })
  const ocrListQ = useQuery({
    queryKey: ['ai-ocr-list-restore', wsId],
    queryFn: () => listOcrJobs({ page: 1, size: 100 }),
    enabled: !!wsId,
  })
  const analysisListQ = useQuery({
    queryKey: ['ai-analysis-list-restore', wsId],
    queryFn: () => listAnalysisJobs({ page: 1, size: 100 }),
    enabled: !!wsId,
  })
  const mappingListQ = useQuery({
    queryKey: ['ai-mapping-list-restore', wsId],
    queryFn: () => listMappingJobs({ page: 1, size: 100 }),
    enabled: !!wsId,
  })
  const reviewListQ = useQuery({
    queryKey: ['ai-review-list-restore', wsId],
    queryFn: () => reviewsApi.list({ page: 1, size: 100 }),
    enabled: !!wsId,
  })

  // 새로고침·다른 메뉴 이동 후 복원 — 최근 100건 안에서 선택 파일의 최신 작업을 찾는다.
  const restoredOcr = useMemo(() => latestByFile(ocrListQ.data?.items, fileId), [ocrListQ.data?.items, fileId])
  const restoredAnalysis = useMemo(() => latestByFile(analysisListQ.data?.items, fileId), [analysisListQ.data?.items, fileId])
  const restoredMapping = useMemo(() => latestByFile(mappingListQ.data?.items, fileId), [mappingListQ.data?.items, fileId])
  const restoredReview = useMemo(() => latestByFile(reviewListQ.data?.items, fileId), [reviewListQ.data?.items, fileId])

  const effectiveOcrId = ocrId ?? restoredOcr?.id
  const effectiveAnalysisId = analysisId ?? restoredAnalysis?.id
  const effectiveMappingId = mappingId ?? restoredMapping?.id
  const effectiveReviewId = reviewId ?? restoredReview?.id

  const ocrQ = useQuery({
    queryKey: ['ai-ocr-detail', wsId, effectiveOcrId],
    queryFn: () => getOcrJob(effectiveOcrId!),
    enabled: !!wsId && !!effectiveOcrId,
    refetchInterval: (query) => {
      const status = (query.state.data as OcrJob | undefined)?.status
      return status && ACTIVE.has(status) ? 1500 : false
    },
  })
  const analysisQ = useQuery({
    queryKey: ['ai-analysis-detail', wsId, effectiveAnalysisId],
    queryFn: () => getAnalysisJob(effectiveAnalysisId!),
    enabled: !!wsId && !!effectiveAnalysisId,
    refetchInterval: (query) => {
      const status = (query.state.data as AnalysisJob | undefined)?.status
      return status && ACTIVE.has(status) ? 2000 : false
    },
  })
  const analysisResultQ = useQuery({
    queryKey: ['ai-analysis-result', wsId, effectiveAnalysisId],
    queryFn: () => getAnalysisResult(effectiveAnalysisId!),
    enabled: !!wsId && !!effectiveAnalysisId && ['completed', 'review'].includes(analysisQ.data?.status ?? ''),
  })

  const ocr = ocrQ.data ?? restoredOcr
  const analysis = analysisQ.data ?? restoredAnalysis
  const mapping = restoredMapping
  const review = restoredReview
  const anyActive = !!(ocr && ACTIVE.has(ocr.status)) || !!(analysis && ACTIVE.has(analysis.status))
  const now = useClock(anyActive)

  const invalidateJobLists = useCallback(() => {
    void queryClient.invalidateQueries({ queryKey: ['ai-ocr-list-restore', wsId] })
    void queryClient.invalidateQueries({ queryKey: ['ai-analysis-list-restore', wsId] })
    void queryClient.invalidateQueries({ queryKey: ['ai-mapping-list-restore', wsId] })
    void queryClient.invalidateQueries({ queryKey: ['ai-review-list-restore', wsId] })
    void queryClient.invalidateQueries({ queryKey: ['ai-ocr-jobs', wsId] })
    void queryClient.invalidateQueries({ queryKey: ['ai-analysis-jobs', wsId] })
    void queryClient.invalidateQueries({ queryKey: ['ai-reviews-pending', wsId] })
  }, [queryClient, wsId])

  /** 자동 실행은 한 번에 한 단계만 진행 — 응답 유실·중복 클릭·새로고침 후에도 서버 상태 기준으로 재개한다. */
  useEffect(() => {
    if (!autoRun || !canWrite || !fileId || !wsId) return
    if (busyRef.current) return
    const generation = generationRef.current

    const advance = async () => {
      busyRef.current = true
      setStepError('')
      try {
        // 1. OCR — 완료 결과가 있으면 서버가 reused=true로 재사용한다.
        const currentOcr = ocr
        if (!currentOcr) {
          const created = await requestOcr(fileId)
          if (generationRef.current !== generation) return
          setOcrId(created.id)
          invalidateJobLists()
          return
        }
        if (currentOcr.status === 'failed') {
          setAutoRun(false) // 자동 재시도하지 않음 — 사용자가 원인 확인 후 재시도
          return
        }
        if (ACTIVE.has(currentOcr.status)) return
        if (!['completed', 'partial'].includes(currentOcr.status)) return

        // 2. AI 분석 — completed/review 외에는 아직 다음 단계로 진행하지 않는다.
        const currentAnalysis = analysis
        if (!currentAnalysis || currentAnalysis.ocr_job_id !== currentOcr.id) {
          const created = await requestAnalysis(currentOcr.id)
          if (generationRef.current !== generation) return
          setAnalysisId(created.id)
          invalidateJobLists()
          return
        }
        if (currentAnalysis.status === 'failed') {
          setAutoRun(false)
          return
        }
        if (ACTIVE.has(currentAnalysis.status)) return
        if (!['completed', 'review'].includes(currentAnalysis.status)) return

        // 3. 매핑 — 서버에서 동기 처리되며 실제 업무 데이터를 생성하지 않는다.
        let currentMapping = mapping
        if (!currentMapping || currentMapping.ai_analysis_id !== currentAnalysis.id) {
          const created = await requestMapping(currentAnalysis.id)
          if (generationRef.current !== generation) return
          setMappingId(created.id)
          invalidateJobLists()
          currentMapping = created
        }
        if (!currentMapping || !currentMapping.target_code) {
          setAutoRun(false)
          return
        }
        // 매핑 status가 failed여도 target_code가 있으면 검토를 생성할 수 있다.
        // 필수값 누락·AI 추출 오류를 사용자가 원본과 비교해 수정하는 것이 검토 단계의 목적이다.
        // 다만 승인·등록은 절대 자동 실행하지 않는다.

        // 4. 검토 생성 — 매핑당 1건 재사용. 등록·승인은 절대 자동 실행하지 않는다.
        if (!review && !effectiveReviewId) {
          const created = await reviewsApi.request(currentMapping.id)
          if (generationRef.current !== generation) return
          setReviewId(created.id)
          invalidateJobLists()
        }
        setAutoRun(false)
        toast.success('검토 작업이 준비되었습니다 — 원본 비교 후 승인 여부를 결정해주세요')
      } catch (e) {
        if (generationRef.current === generation) {
          // 다른 세션/새로고침에서 이미 작업이 진행 중이면 오류로 종료하지 않고 서버 목록을 다시 조회해 해당 작업에 연결한다.
          if (e instanceof ApiError && ['OCR_ALREADY_RUNNING', 'ANALYSIS_ALREADY_RUNNING'].includes(e.code)) {
            invalidateJobLists()
          } else {
            setStepError(toUserMessage(e))
            setAutoRun(false)
          }
        }
      } finally {
        busyRef.current = false
      }
    }

    void advance()
  }, [autoRun, canWrite, fileId, wsId, ocr, analysis, mapping, review, effectiveReviewId, invalidateJobLists])

  const retryOcr = async () => {
    if (!ocr) return
    try {
      const retried = await retryOcrJob(ocr.id)
      setOcrId(retried.id)
      setAutoRun(true)
      invalidateJobLists()
    } catch (e) { toast.error(toUserMessage(e)) }
  }

  const retryAnalysis = async () => {
    if (!analysis) return
    try {
      const retried = await retryAnalysisJob(analysis.id)
      setAnalysisId(retried.id)
      setAutoRun(true)
      invalidateJobLists()
    } catch (e) { toast.error(toUserMessage(e)) }
  }

  const restartMapping = async () => {
    if (!analysis) return
    try {
      const created = await requestMapping(analysis.id, true)
      setMappingId(created.id)
      setAutoRun(true)
      invalidateJobLists()
    } catch (e) { toast.error(toUserMessage(e)) }
  }

  const files = filesQ.data?.items ?? []
  const selectedFile = files.find((f) => f.id === fileId)

  return (
    <div className="space-y-4">
      <Card title="분석할 문서 선택">
        <div className="flex flex-col gap-3 md:flex-row md:items-end">
          <div className="flex-1">
            <Select
              aria-label="분석할 파일"
              value={fileId ?? ''}
              onChange={(e) => {
                const next = e.target.value ? Number(e.target.value) : undefined
                generationRef.current += 1 // 이전 파일의 비동기 응답 폐기
                setFileId(next)
                setOcrId(undefined)
                setAnalysisId(undefined)
                setMappingId(undefined)
                setReviewId(undefined)
                setAutoRun(false)
                setStepError('')
              }}
            >
              <option value="">파일을 선택해주세요</option>
              {files.map((f) => <option key={f.id} value={f.id}>{f.original_name}</option>)}
            </Select>
          </div>
          <Button disabled={!canWrite || !fileId || autoRun || anyActive} onClick={() => setAutoRun(true)}>
            {ocr || analysis || mapping || review ? '분석 재개' : '분석 시작'}
          </Button>
        </div>
        {!canWrite && <p className="mt-2 text-sm text-amber-700">조회 전용 역할은 OCR·AI 분석·매핑을 실행할 수 없습니다.</p>}
        {filesQ.isLoading && <Spinner />}
        {filesQ.error && <ErrorState error={filesQ.error} onRetry={() => filesQ.refetch()} />}
        {!filesQ.isLoading && files.length === 0 && <EmptyState message="먼저 문서 업로드 탭에서 파일을 업로드해주세요" />}
        <p className="mt-2 text-xs text-slate-400">
          재개는 서버의 최근 작업 100건을 조회해 복원합니다. 브라우저를 닫아도 OCR·AI 분석은 서버에서 계속되지만,
          매핑·검토 생성은 자동 진행되지 않으므로 이 화면에서 다시 재개해야 합니다.
        </p>
      </Card>

      {stepError && (
        <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
          {stepError} — 네트워크 상태를 확인한 뒤 분석 재개를 눌러주세요.
        </div>
      )}

      {selectedFile && (
        <div className="grid gap-4 xl:grid-cols-2">
          <OcrPanel job={ocr} now={now} onRetry={retryOcr} canWrite={canWrite} />
          <AnalysisPanel job={analysis} result={analysisResultQ.data} now={now} onRetry={retryAnalysis} canWrite={canWrite} />
        </div>
      )}

      {(mapping || effectiveMappingId) && (
        <Card title="업무 매핑 및 검토 생성">
          {mapping ? (
            <div className="space-y-3 text-sm">
              <div className="flex flex-wrap items-center gap-2">
                <StatusBadge status={mapping.status} />
                <span>매핑 작업 #{mapping.id}</span>
                <span className="text-slate-500">문서 유형: {mapping.doc_type_code}</span>
                <span className="text-slate-500">등록 대상: {mapping.target_code ?? '없음'}</span>
                {mapping.direction && <span className="text-slate-500">방향: {mapping.direction}</span>}
              </div>
              {mapping.errors.length > 0 && (
                <ul className="rounded-lg border border-red-200 bg-red-50 p-3 text-red-700">
                  {mapping.errors.map((x) => <li key={x}>• {x}</li>)}
                </ul>
              )}
              {mapping.warnings.length > 0 && (
                <ul className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-amber-800">
                  {mapping.warnings.map((x) => <li key={x}>• {x}</li>)}
                </ul>
              )}
              {mapping.duplicates?.review_required && (
                <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-amber-800">
                  중복 가능성이 있습니다: {mapping.duplicates.summary || '기존 업무와 비교해 확인해주세요'}
                </p>
              )}
              {mapping.status === 'failed' && (
                <p className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-amber-800">
                  매핑 검증에 실패한 항목이 있습니다. 등록 대상이 확인된 경우 검토 화면에서 원문을 보고 누락값을 수정할 수 있으며,
                  문서 판독 자체가 잘못됐다면 매핑을 재시도해주세요.
                </p>
              )}
              {mapping.status === 'failed' && canWrite && (
                <Button variant="secondary" onClick={restartMapping}>매핑 재시도</Button>
              )}
            </div>
          ) : <Spinner />}
          {effectiveReviewId && (
            <div className="mt-4 rounded-lg border border-emerald-200 bg-emerald-50 p-4">
              <p className="text-sm text-emerald-800">
                검토 작업 #{effectiveReviewId}이 준비되었습니다. 승인과 실제 업무 등록은 별도의 명시적 확인 후에만 진행됩니다.
              </p>
              <Button className="mt-3" onClick={() => onOpenReview(effectiveReviewId)}>
                검토 화면으로 이동
              </Button>
            </div>
          )}
        </Card>
      )}
    </div>
  )
}

function OcrPanel({ job, now, onRetry, canWrite }: {
  job?: OcrJob
  now: number
  onRetry: () => void
  canWrite: boolean
}) {
  return (
    <Card title="1단계 — OCR 원문 추출">
      {!job && <EmptyState message="아직 OCR 작업이 없습니다" />}
      {job && (
        <div className="space-y-3 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={job.status} />
            <span>작업 #{job.id}</span>
            <span className="text-slate-500">엔진: {job.engine ?? '대기'}</span>
            <span className="text-slate-500">언어: {job.languages}</span>
            {job.reused && <span className="text-emerald-700">기존 결과 재사용</span>}
          </div>
          <div className="grid grid-cols-2 gap-2 text-xs text-slate-500 md:grid-cols-4">
            <span>페이지: {job.processed_pages}/{job.total_pages ?? '-'}</span>
            <span>신뢰도: {job.confidence ?? '-'}</span>
            <span>서버 처리 시간: {fmtElapsed(job.elapsed_ms)}</span>
            <span>현재 경과: {ACTIVE.has(job.status) ? fmtLiveElapsed(job.created_at, now) : '-'}</span>
          </div>
          {job.error_detail && <p className="rounded-lg bg-red-50 p-2 text-red-700">{job.error_code}: {job.error_detail}</p>}
          {job.warnings.length > 0 && <p className="rounded-lg bg-amber-50 p-2 text-amber-800">{job.warnings.join(' / ')}</p>}
          {job.status === 'failed' && (
            <div className="space-y-2">
              <p className="text-xs text-slate-500">interrupted를 포함한 실패 작업은 자동 재시도하지 않습니다. 원인을 확인한 뒤 재시도해주세요.</p>
              <Button variant="secondary" disabled={!canWrite} onClick={onRetry}>OCR 재시도</Button>
            </div>
          )}
          {job.pages && job.pages.length > 0 && (
            <details className="rounded-lg border border-slate-200 p-3">
              <summary className="cursor-pointer font-medium text-slate-700">페이지별 OCR 원문 보기</summary>
              <div className="mt-3 max-h-80 space-y-3 overflow-auto">
                {job.pages.map((p) => (
                  <div key={p.page} className="rounded bg-slate-50 p-3">
                    <div className="mb-1 flex justify-between text-xs text-slate-500">
                      <span>{p.page}페이지 · {p.method}</span>
                      <span>{p.char_count}자 · 신뢰도 {p.confidence ?? '-'}</span>
                    </div>
                    <pre className="whitespace-pre-wrap break-words text-xs text-slate-800">{p.text || '(추출된 텍스트 없음)'}</pre>
                    {(p.warning || p.error) && <p className="mt-1 text-xs text-amber-700">{p.warning ?? p.error}</p>}
                  </div>
                ))}
              </div>
            </details>
          )}
        </div>
      )}
    </Card>
  )
}

function AnalysisPanel({ job, result, now, onRetry, canWrite }: {
  job?: AnalysisJob
  result?: AnalysisResult
  now: number
  onRetry: () => void
  canWrite: boolean
}) {
  return (
    <Card title="2단계 — AI 문서 분석">
      {!job && <EmptyState message="OCR 완료 후 AI 분석이 시작됩니다" />}
      {job && (
        <div className="space-y-3 text-sm">
          <div className="flex flex-wrap items-center gap-2">
            <StatusBadge status={job.status} />
            <span>분석 #{job.id}</span>
            <span className={job.is_real_llm ? 'text-emerald-700' : 'text-slate-600'}>
              {job.is_real_llm ? '실제 LLM 분석' : job.provider === 'rules' ? '규칙 기반 분석' : job.provider === 'mock' ? 'Mock 분석' : job.provider}
            </span>
            {job.model && <span className="text-slate-500">{job.model}</span>}
            {job.reused && <span className="text-emerald-700">기존 결과 재사용</span>}
          </div>
          <div className="grid grid-cols-2 gap-2 text-xs text-slate-500 md:grid-cols-4">
            <span>문서 유형: {job.doc_type ?? '미확정'}</span>
            <span>검토 필요: {job.needs_review ? '예' : '아니오'}</span>
            <span>서버 처리 시간: {fmtElapsed(job.elapsed_ms)}</span>
            <span>현재 경과: {ACTIVE.has(job.status) ? fmtLiveElapsed(job.created_at, now) : '-'}</span>
          </div>
          {job.error_detail && <p className="rounded-lg bg-red-50 p-2 text-red-700">{job.error_code}: {job.error_detail}</p>}
          {job.review_reason && <p className="rounded-lg bg-amber-50 p-2 text-amber-800">검토 사유: {job.review_reason}</p>}
          {job.warnings.length > 0 && <p className="rounded-lg bg-amber-50 p-2 text-amber-800">{job.warnings.join(' / ')}</p>}
          {job.status === 'failed' && <Button variant="secondary" disabled={!canWrite} onClick={onRetry}>AI 분석 재시도</Button>}
          {result && (
            <details className="rounded-lg border border-slate-200 p-3" open>
              <summary className="cursor-pointer font-medium text-slate-700">구조화 결과 및 원문 근거</summary>
              <div className="mt-3 grid gap-3 lg:grid-cols-2">
                <div>
                  <h4 className="mb-2 text-xs font-semibold text-slate-500">AI 추출값</h4>
                  <dl className="space-y-1 text-xs">
                    {Object.entries(result.extracted ?? {}).filter(([k]) => k !== 'items').map(([k, v]) => (
                      <div key={k} className="grid grid-cols-3 gap-2">
                        <dt className="text-slate-500">{k}</dt>
                        <dd className="col-span-2 break-words text-slate-800">{v == null ? '-' : typeof v === 'object' ? JSON.stringify(v) : String(v)}</dd>
                      </div>
                    ))}
                  </dl>
                  {Array.isArray(result.extracted?.items) && (
                    <div className="mt-3">
                      <h4 className="mb-1 text-xs font-semibold text-slate-500">품목</h4>
                      <pre className="max-h-36 overflow-auto rounded bg-slate-50 p-2 text-xs">{JSON.stringify(result.extracted.items, null, 2)}</pre>
                    </div>
                  )}
                </div>
                <div>
                  <h4 className="mb-2 text-xs font-semibold text-slate-500">원문 근거</h4>
                  <div className="max-h-72 space-y-2 overflow-auto">
                    {Object.entries(result.evidence ?? {}).map(([field, ev]) => (
                      <div key={field} className="rounded bg-slate-50 p-2 text-xs">
                        <div className="font-medium text-slate-700">{field}</div>
                        <div className="mt-1 whitespace-pre-wrap break-words text-slate-600">{String(ev?.raw ?? JSON.stringify(ev))}</div>
                        {ev?.warning && <div className="mt-1 text-amber-700">{String(ev.warning)}</div>}
                      </div>
                    ))}
                  </div>
                  <p className="mt-2 text-xs text-slate-400">
                    토큰 입력 {result.input_tokens ?? '-'} / 출력 {result.output_tokens ?? '-'} · 비용 {result.cost_krw == null ? '0원 또는 미집계' : `${result.cost_krw}원${result.cost_estimated ? '(추정)' : '(실제)'}`}
                  </p>
                </div>
              </div>
            </details>
          )}
        </div>
      )}
    </Card>
  )
}
