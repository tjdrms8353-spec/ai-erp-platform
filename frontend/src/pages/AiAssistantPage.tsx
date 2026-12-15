/** AI 업무 비서 — 자연어 질의와 실제 LLM 답변(5단계-3).
 *
 * 사용자가 자연어로 질문하면 서버가 설정된 AI Provider(로컬 Ollama/외부 Gemini/규칙)로 의도를 분류하고
 * 허용된 조회 도구를 자동 선택해 실제 데이터를 조회한 뒤 답변을 생성한다. 업무 변경은
 * AI 제안→사용자 승인→실행의 분리 구조를 따른다. 수동 도구 실행은 관리자 전용 개발 검증용이다.
 */
import { useEffect, useMemo, useRef, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'

import {
  askAssistantQuestion,
  retryAssistantMessage,
  archiveAssistantConversation,
  createAssistantConversation,
  executeAssistantTool,
  getAssistantProviderStatus,
  listAssistantConversations,
  listAssistantMessages,
  listAssistantToolRuns,
  listAssistantTools,
  updateAssistantConversation,
  type AssistantMessage,
  type AssistantToolSpec,
  type ToolResultEnvelope,
} from '@/api/assistant'
import ToolResultView from '@/components/ToolResultView'
import { Button, Card, DataTable, EmptyState, ErrorState, Field, Input, PageHeader, Select, Spinner, StatusBadge , toast } from '@/components/ui'
import ProposalCard from '@/components/ProposalCard'
import { formatDateTime, formatKRW } from '@/lib/format'
import { useCurrentWorkspace } from '@/lib/useCurrentWorkspace'

export default function AiAssistantPage() {
  const { current } = useCurrentWorkspace()
  const wsId = current?.id
  const queryClient = useQueryClient()

  const [selectedConversationId, setSelectedConversationId] = useState<number | null>(null)
  const [includeArchived, setIncludeArchived] = useState(false)
  const [messageText, setMessageText] = useState('')
  const [conversationSearch, setConversationSearch] = useState('')
  const [convListOpen, setConvListOpen] = useState(false) // 모바일 대화 목록 접기/펼치기

  // 스마트 스크롤 — 사용자가 이전 내용을 읽고 있으면 강제로 내리지 않는다.
  const chatScrollRef = useRef<HTMLDivElement>(null)
  const nearBottomRef = useRef(true)
  const handleChatScroll = () => {
    const el = chatScrollRef.current
    if (!el) return
    nearBottomRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80
  }
  const scrollToBottom = () => {
    const el = chatScrollRef.current
    if (el) el.scrollTop = el.scrollHeight
  }
  const providerQuery = useQuery({
    queryKey: ['assistant', wsId, 'provider'],
    queryFn: getAssistantProviderStatus,
    enabled: !!wsId,
  })
  const toolsQuery = useQuery({
    queryKey: ['assistant', wsId, 'tools'],
    queryFn: listAssistantTools,
    enabled: !!wsId,
  })
  const conversationsQuery = useQuery({
    queryKey: ['assistant', wsId, 'conversations', includeArchived],
    queryFn: () => listAssistantConversations({ size: 50, include_archived: includeArchived }),
    enabled: !!wsId,
  })

  const conversations = useMemo(() => conversationsQuery.data?.items ?? [], [conversationsQuery.data])
  const filteredConversations = useMemo(() => {
    const q = conversationSearch.trim().toLowerCase()
    if (!q) return conversations
    return conversations.filter((c) => c.title.toLowerCase().includes(q))
  }, [conversations, conversationSearch])
  const selectedConversation = conversations.find((c) => c.id === selectedConversationId) ?? conversations[0] ?? null
  const activeSelectedConversationId = selectedConversation?.id ?? null

  const messagesQuery = useQuery({
    queryKey: ['assistant', wsId, 'messages', activeSelectedConversationId],
    queryFn: () => listAssistantMessages(activeSelectedConversationId!, { size: 100 }),
    enabled: !!wsId && !!activeSelectedConversationId,
    // 처리 중인 응답이 있을 때만 3초 간격 polling — 완료 후 자동 종료(불필요한 반복 호출 방지)
    refetchInterval: (query) => {
      const items = query.state.data?.items ?? []
      const active = items.some((m) => ['pending', 'processing', 'querying', 'answering'].includes(m.status))
      return active ? 3000 : false
    },
  })

  useEffect(() => {
    if (nearBottomRef.current) scrollToBottom()
  }, [messagesQuery.data?.items?.length])

  // 대화의 조회 도구 실행 결과 — 시각화 데이터. 서버는 사용자·워크스페이스 격리를 강제한다.
  const toolRunsQuery = useQuery({
    queryKey: ['assistant', wsId, 'tool-runs', activeSelectedConversationId],
    queryFn: () => listAssistantToolRuns({ conversation_id: activeSelectedConversationId!, size: 100 }),
    enabled: !!wsId && !!activeSelectedConversationId,
    // 응답 처리 중에만 3초 간격 polling — 도구 실행은 답변 생성보다 먼저 완료되므로
    // 메시지 완료 시점의 일회성 갱신만으로는 최신 실행 결과를 놓칠 수 있다. 완료 후 자동 종료.
    refetchInterval: () => {
      const items = messagesQuery.data?.items ?? []
      const active = items.some((m) => ['pending', 'processing', 'querying', 'answering'].includes(m.status))
      return active ? 3000 : false
    },
  })

  // 메시지 ID별 실행 결과 그룹 — 메시지마다 여러 도구가 실행될 수 있다(복합 조회 최대 4개)
  const toolRunsByMessage = useMemo(() => {
    const map = new Map<number, import('@/api/assistant').AssistantToolRun[]>()
    for (const run of toolRunsQuery.data?.items ?? []) {
      if (run.message_id == null) continue
      const list = map.get(run.message_id) ?? []
      list.push(run)
      map.set(run.message_id, list)
    }
    return map
  }, [toolRunsQuery.data])

  const invalidateConversations = () => {
    queryClient.invalidateQueries({ queryKey: ['assistant', wsId, 'conversations'] })
  }

  // 동일 업무 제안 중복 카드 방지 — 제안 ID별로 가장 최근에 참조한 메시지 ID를 계산한다.
  // 최신 메시지의 카드만 수정·승인·실행 가능하고, 이전 메시지의 카드는 읽기 전용 이력으로 표시한다.
  const latestProposalMessageId = useMemo(() => {
    const map = new Map<number, number>()
    for (const m of messagesQuery.data?.items ?? []) {
      const pid = m.meta_json?.proposal_id
      if (pid != null) map.set(pid, m.id) // 메시지는 시간순 — 나중 항목이 덮어써 최신이 됨
    }
    return map
  }, [messagesQuery.data])

  const createConversationMutation = useMutation({
    mutationFn: () => createAssistantConversation({ title: '새 AI 비서 대화' }),
    onSuccess: (conv) => {
      setSelectedConversationId(conv.id)
      invalidateConversations()
    },
  })
  const archiveMutation = useMutation({
    mutationFn: (id: number) => archiveAssistantConversation(id),
    onSuccess: invalidateConversations,
  })
  const restoreMutation = useMutation({
    mutationFn: (id: number) => updateAssistantConversation(id, { status: 'active' }),
    onSuccess: invalidateConversations,
  })
  const askMutation = useMutation({
    mutationFn: () => askAssistantQuestion(activeSelectedConversationId!, { content: messageText }),
    onSuccess: () => {
      setMessageText('')
      queryClient.invalidateQueries({ queryKey: ['assistant', wsId, 'messages', activeSelectedConversationId] })
      queryClient.invalidateQueries({ queryKey: ['assistant', wsId, 'tool-runs', activeSelectedConversationId] })
      invalidateConversations()
    },
  })
  const retryMutation = useMutation({
    mutationFn: (messageId: number) => retryAssistantMessage(activeSelectedConversationId!, messageId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['assistant', wsId, 'messages', activeSelectedConversationId] })
      queryClient.invalidateQueries({ queryKey: ['assistant', wsId, 'tool-runs', activeSelectedConversationId] })
    },
  })

  return (
    <div className="space-y-4">
      <PageHeader
        title="AI 업무 비서"
        description="현재 워크스페이스 범위의 데이터를 자연어로 조회하고, 업무 등록은 AI 제안→사용자 승인 후에만 실행됩니다."
      />

      <ProviderStatusCard query={providerQuery} />

      {providerQuery.data && !['ollama', 'rules', 'mock'].includes(providerQuery.data.provider) && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-800">
          외부 AI({providerQuery.data.provider})가 활성화되어 있습니다. 명령 해석에 필요한 가명화된 질문 구조만 전송되며 조회 결과·대화 기록·문서 원문은 전송되지 않습니다.
          민감 패턴은 서버에서 마스킹합니다. 무료 이용 시 전송 데이터가 제공사의 제품 개선에 사용될 수 있으므로 기밀 정보는 입력하지 마세요.
        </div>
      )}

      <div className="rounded-xl border border-blue-100 bg-blue-50 px-4 py-3 text-sm text-blue-800">
        자연어로 업무 데이터를 조회하거나 등록을 요청할 수 있습니다. 모든 수치는 서버가 실제 데이터에서 계산하며,
        업무 생성·수정·삭제는 AI가 제안만 생성하고 사용자가 직접 승인해야 실행됩니다.
      </div>

      <div className="grid gap-4 xl:grid-cols-[320px_minmax(0,1fr)]">
        <Card title="대화" className={convListOpen ? '' : 'max-xl:hidden'} actions={
          <div className="flex items-center gap-1">
            <Button className="px-2 py-1 text-xs" onClick={() => createConversationMutation.mutate()} disabled={createConversationMutation.isPending}>
              새 대화
            </Button>
            <Button variant="secondary" className="px-2 py-1 text-xs xl:hidden" onClick={() => setConvListOpen(false)} aria-label="대화 목록 닫기">
              닫기
            </Button>
          </div>
        }>
          <div className="mb-2">
            <Input
              value={conversationSearch}
              onChange={(e) => setConversationSearch(e.target.value)}
              placeholder="대화 제목 검색"
              aria-label="대화 제목 검색"
              className="text-xs"
            />
          </div>
          <label className="mb-3 flex items-center gap-2 text-xs text-slate-500">
            <input type="checkbox" checked={includeArchived} onChange={(e) => setIncludeArchived(e.target.checked)} />
            보관된 대화 포함
          </label>
          {conversationsQuery.isLoading && <Spinner />}
          {conversationsQuery.isError && <ErrorState error={conversationsQuery.error} onRetry={() => conversationsQuery.refetch()} />}
          {conversationsQuery.data && conversations.length === 0 && (
            <EmptyState message="아직 대화가 없습니다. 새 대화를 만들어 질의 메모를 저장할 수 있습니다." />
          )}
          {conversations.length > 0 && filteredConversations.length === 0 && (
            <p className="mb-2 text-xs text-slate-400">검색 결과가 없습니다.</p>
          )}
          <div className="space-y-2">
            {filteredConversations.map((conv) => (
              <button
                key={conv.id}
                type="button"
                onClick={() => setSelectedConversationId(conv.id)}
                className={`w-full rounded-lg border px-3 py-2 text-left transition-colors ${
                  activeSelectedConversationId === conv.id ? 'border-blue-300 bg-blue-50' : 'border-slate-200 bg-white hover:bg-slate-50'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-sm font-medium text-slate-700">{conv.title}</span>
                  {conv.status === 'archived' && <span className="text-[10px] text-slate-400">보관됨</span>}
                </div>
                <div className="mt-1 text-xs text-slate-400">
                  {conv.last_message_at ? `최근 메시지 ${formatDateTime(conv.last_message_at)}` : '메시지 없음'}
                </div>
              </button>
            ))}
          </div>
        </Card>

        <div className="space-y-4 min-w-0">
          {(current?.role === 'owner' || current?.role === 'admin') && (
          <details className="rounded-xl border border-slate-200 bg-white">
            <summary className="cursor-pointer px-4 py-3 text-sm font-medium text-slate-600">
              조회 도구 직접 실행(관리자 개발 검증용) — 자연어 질의는 아래 대화에서 바로 사용할 수 있습니다
            </summary>
            <div className="border-t border-slate-100 p-4">
              {toolsQuery.isLoading && <Spinner />}
              {toolsQuery.isError && <ErrorState error={toolsQuery.error} onRetry={() => toolsQuery.refetch()} />}
              {toolsQuery.data && toolsQuery.data.length === 0 && (
                <EmptyState message="현재 워크스페이스에서 사용할 수 있는 조회 도구가 없습니다. 모듈 활성화 상태를 확인해주세요." />
              )}
              {toolsQuery.data && toolsQuery.data.length > 0 && (
                <ToolRunner tools={toolsQuery.data} conversationId={selectedConversation?.status === 'active' ? selectedConversation.id : null} />
              )}
            </div>
          </details>
          )}

          <Card title="AI 비서 대화" className="min-w-0" actions={
            <Button variant="secondary" className="px-2 py-1 text-xs xl:hidden" onClick={() => setConvListOpen(true)} aria-label="대화 목록 열기">
              대화 목록
            </Button>
          }>
            {!selectedConversation && <EmptyState message="대화를 선택하거나 새 대화를 만들어주세요." />}
            {selectedConversation && (
              <>
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <div className="text-sm font-medium text-slate-700">{selectedConversation.title}</div>
                    <div className="text-xs text-slate-400">대화는 현재 사용자에게만 보이며 같은 기업 워크스페이스라도 자동 공유되지 않습니다.</div>
                  </div>
                  {selectedConversation.status === 'active' ? (
                    <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => archiveMutation.mutate(selectedConversation.id)}>
                      보관
                    </Button>
                  ) : (
                    <Button variant="secondary" className="px-2 py-1 text-xs" onClick={() => restoreMutation.mutate(selectedConversation.id)}>
                      다시 활성화
                    </Button>
                  )}
                </div>

                {messagesQuery.isLoading && <Spinner />}
                {messagesQuery.isError && <ErrorState error={messagesQuery.error} onRetry={() => messagesQuery.refetch()} />}
                {messagesQuery.data && messagesQuery.data.items.length === 0 && (
                  <SuggestedQuestions
                    workspaceType={current?.type ?? null}
                    role={current?.role ?? null}
                    onPick={(q) => setMessageText(q)}
                    disabled={selectedConversation.status !== 'active' || askMutation.isPending}
                  />
                )}
                {messagesQuery.data && messagesQuery.data.items.length > 0 && (
                  <div
                    ref={chatScrollRef}
                    onScroll={handleChatScroll}
                    className="mb-3 max-h-[32rem] space-y-3 overflow-y-auto rounded-lg bg-slate-50 p-3"
                    aria-live="polite"
                    aria-label="대화 메시지 목록"
                  >
                    {messagesQuery.data.items.map((msg) => (
                      <ChatBubble
                        key={msg.id}
                        msg={msg}
                        onRetry={(id) => retryMutation.mutate(id)}
                        retrying={retryMutation.isPending}
                        toolRuns={toolRunsByMessage.get(msg.id)}
                        isLatestProposalRef={
                          msg.meta_json?.proposal_id != null
                            ? latestProposalMessageId.get(msg.meta_json.proposal_id) === msg.id
                            : true
                        }
                      />
                    ))}
                    <div className="sticky bottom-0 flex justify-end">
                      <button
                        type="button"
                        onClick={scrollToBottom}
                        className="rounded-full border border-slate-300 bg-white/90 px-2.5 py-1 text-[10px] text-slate-500 shadow-sm hover:bg-slate-50"
                        aria-label="최신 메시지로 이동"
                      >
                        ↓ 최신 메시지
                      </button>
                    </div>
                  </div>
                )}

                <MessageComposer
                  value={messageText}
                  onChange={setMessageText}
                  disabled={selectedConversation.status !== 'active'}
                  sending={askMutation.isPending}
                  maxLength={4000}
                  onSubmit={() => askMutation.mutate()}
                />
                {askMutation.isError && (
                  <>
                    <ErrorState error={askMutation.error} />
                    <p className="mt-1 text-xs text-slate-500">전송에 실패했습니다 — 입력 내용은 입력창에 보존되어 있으니 다시 전송할 수 있습니다.</p>
                  </>
                )}
                <p className="mt-2 text-xs text-slate-400">
                  질문은 서버에 설정된 AI Provider가 처리합니다. 처리 중에는 페이지를 이동해도 서버 작업이 유지되며, 돌아오면 상태가 복원됩니다.
                </p>
              </>
            )}
          </Card>
        </div>
      </div>
    </div>
  )
}


/** 새 대화 추천 질문 — 워크스페이스 유형과 사용자 권한에 맞는 예시를 제공한다.
 * 클릭하면 입력창에 채워질 뿐 자동 전송·자동 실행되지 않는다.
 * viewer에게는 쓰기(등록) 유형 추천을 표시하지 않는다.
 */
const SUGGESTIONS: Record<string, { text: string; write?: boolean }[]> = {
  COMPANY: [
    { text: '이번 달 매출과 미수금 알려줘' },
    { text: '아직 입고되지 않은 발주가 있어?' },
    { text: '재고가 10개 미만인 상품 알려줘' },
    { text: '이번 달 기업 경비를 분석해줘' },
    { text: '매입 발주 초안을 작성하고 싶어', write: true },
    { text: '새로운 거래처를 등록하고 싶어', write: true },
  ],
  PERSONAL: [
    { text: '이번 달 수입과 지출 알려줘' },
    { text: '가장 많이 지출한 카테고리는 뭐야?' },
    { text: '내 계좌 잔액과 카드 부채 알려줘' },
    { text: '오늘 일정과 미완료 할 일 알려줘' },
    { text: '오늘 사용한 지출을 등록하고 싶어', write: true },
    { text: '새로운 일정을 등록하고 싶어', write: true },
  ],
}

function SuggestedQuestions({ workspaceType, role, onPick, disabled }: {
  workspaceType: string | null
  role: string | null
  onPick: (q: string) => void
  disabled: boolean
}) {
  const key = workspaceType === 'PERSONAL' ? 'PERSONAL' : 'COMPANY' // SOLE_PROPRIETOR는 기업형 예시 사용
  const canWrite = role !== 'viewer'
  const items = (SUGGESTIONS[key] ?? []).filter((s) => canWrite || !s.write)
  return (
    <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50/60 p-4" data-testid="suggested-questions">
      <p className="text-sm font-medium text-slate-600">AI 비서에게 물어볼 수 있는 예시</p>
      <p className="mt-0.5 text-xs text-slate-400">질문을 누르면 입력창에 채워집니다 — 바로 전송되지 않으니 확인 후 보내주세요.</p>
      <div className="mt-3 flex flex-wrap gap-2">
        {items.map((s) => (
          <button
            key={s.text}
            type="button"
            disabled={disabled}
            onClick={() => onPick(s.text)}
            className="rounded-full border border-blue-200 bg-white px-3 py-1.5 text-xs text-blue-700 transition-colors hover:bg-blue-50 disabled:opacity-50"
          >
            {s.text}
          </button>
        ))}
      </div>
    </div>
  )
}

/** 메시지 입력창 — 여러 줄·자동 높이·한국어 IME 조합 보호·중복 전송 방지.
 *
 * - Enter 전송 / Shift+Enter 줄바꿈
 * - IME 조합 중(nativeEvent.isComposing)에는 Enter로 전송하지 않음 — 한국어 입력 필수 처리
 * - 전송 중에는 입력창과 버튼을 잠가 중복 제출 방지
 */
function MessageComposer({ value, onChange, disabled, sending, maxLength, onSubmit }: {
  value: string
  onChange: (v: string) => void
  disabled: boolean
  sending: boolean
  maxLength: number
  onSubmit: () => void
}) {
  const ref = useRef<HTMLTextAreaElement>(null)

  // 자동 높이 조절 — 내용에 맞춰 늘리되 최대 8줄까지만
  useEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${Math.min(el.scrollHeight, 8 * 24)}px`
  }, [value])

  const canSend = !!value.trim() && !disabled && !sending

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key !== 'Enter' || e.shiftKey) return
    // 한국어 IME 조합 중 Enter는 조합 확정용 — 전송하면 안 됨
    if (e.nativeEvent.isComposing) return
    e.preventDefault()
    if (canSend) onSubmit()
  }

  return (
    <div>
      <div className="flex items-end gap-2">
        <textarea
          ref={ref}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={handleKeyDown}
          placeholder={disabled ? '보관된 대화입니다' : '질문을 입력하세요 (예: 이번 달 매출 알려줘) — Enter 전송, Shift+Enter 줄바꿈'}
          disabled={disabled || sending}
          maxLength={maxLength}
          rows={1}
          aria-label="AI 비서 질문 입력"
          className="w-full resize-none rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 disabled:bg-slate-50"
        />
        <Button onClick={onSubmit} disabled={!canSend} aria-label="질문 전송" className="shrink-0 whitespace-nowrap">
          {sending ? '전송 중…' : '질문'}
        </Button>
      </div>
      {value.length > maxLength * 0.9 && (
        <p className="mt-1 text-right text-[10px] text-slate-400" aria-live="polite">
          {value.length.toLocaleString('ko-KR')} / {maxLength.toLocaleString('ko-KR')}자
        </p>
      )}
    </div>
  )
}

const STATUS_LABELS: Record<string, string> = {
  pending: '대기 중',
  processing: '의도 분석 중',
  querying: '업무 데이터 조회 중',
  answering: '답변 생성 중',
  needs_clarification: '추가 확인 필요',
  failed: '실패',
  interrupted: '중단됨',
}

/** 채팅 메시지 버블 — 사용자/AI 구분, 처리 상태·조회 도구·출처 링크·재시도 표시 */
function ChatBubble({ msg, onRetry, retrying, isLatestProposalRef = true, toolRuns }: {
  msg: AssistantMessage
  onRetry: (id: number) => void
  retrying: boolean
  /** 동일 제안을 참조하는 여러 메시지 중 가장 최신 메시지인지 — 아니면 카드는 읽기 전용 이력 */
  isLatestProposalRef?: boolean
  /** 이 메시지에서 실행된 조회 도구의 실제 결과 — 서버 저장값만 사용(LLM 생성 수치 아님) */
  toolRuns?: import('@/api/assistant').AssistantToolRun[]
}) {
  const meta = msg.meta_json ?? {}
  if (msg.role === 'user') {
    return (
      <div className="flex justify-end">
        <div className="min-w-0 max-w-[85%] rounded-2xl rounded-br-sm bg-blue-600 px-4 py-2 text-white">
          <p className="whitespace-pre-wrap text-sm">{msg.content}</p>
          <div className="mt-1 text-right text-[10px] text-blue-200">{formatDateTime(msg.created_at)}</div>
        </div>
      </div>
    )
  }
  const active = ['pending', 'processing', 'querying', 'answering'].includes(msg.status)
  const failed = msg.status === 'failed' || msg.status === 'interrupted'
  return (
    <div className="flex justify-start">
      <div className="min-w-0 max-w-[90%] rounded-2xl rounded-bl-sm border border-slate-200 bg-white px-4 py-2">
        <div className="mb-1 flex items-center gap-2 text-[10px] text-slate-400">
          <span>AI 비서</span>
          {meta.intent_is_real_llm ? (
            <span className="rounded bg-emerald-50 px-1 text-emerald-700">실제 LLM 분석</span>
          ) : meta.prompt_version ? (
            <span className="rounded bg-slate-100 px-1 text-slate-500">규칙 기반 분류</span>
          ) : null}
          <span>{formatDateTime(msg.created_at)}</span>
        </div>
        {active && (
          <div className="flex items-center gap-2 text-sm text-blue-600">
            <Spinner />
            <span>{STATUS_LABELS[msg.status] ?? '처리 중'}…</span>
          </div>
        )}
        {msg.content && <p className="whitespace-pre-wrap text-sm text-slate-800">{msg.content}</p>}
        {msg.content && !active && (
          <button
            type="button"
            onClick={() => {
              navigator.clipboard?.writeText(msg.content).then(
                () => toast.success('답변을 복사했습니다.'),
                () => toast.error('복사에 실패했습니다.'),
              )
            }}
            className="-mb-1 -ml-2 mt-1 inline-block px-2 py-1.5 text-[10px] text-slate-400 underline hover:text-slate-600"
            aria-label="답변 복사"
          >
            복사
          </button>
        )}
        {msg.status === 'needs_clarification' && (
          <p className="mt-1 text-xs text-amber-600">추가 정보가 필요합니다 — 위 질문에 답변해주세요.</p>
        )}
        {meta.write_blocked && (
          <p className="mt-1 text-xs text-slate-500">업무 변경은 이 단계에서 실행되지 않습니다.</p>
        )}
        {meta.proposal_id != null && isLatestProposalRef && <ProposalCard proposalId={meta.proposal_id} />}
        {meta.proposal_id != null && !isLatestProposalRef && (
          <div className="mt-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-500" data-testid="stale-proposal-note">
            업무 제안 #{meta.proposal_id} — 이후 대화에서 갱신되었습니다. 최신 카드에서만 수정·승인·실행할 수 있습니다. (읽기 전용 이력)
          </div>
        )}
        {meta.answer_fallback && (
          <p className="mt-1 text-xs text-slate-400">AI 설명 대신 서버가 검증한 결과 요약으로 안내합니다.</p>
        )}
        {meta.tool_runs && meta.tool_runs.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-1">
            {meta.tool_runs.map((r, i) => (
              <span key={i} className={`rounded-full px-2 py-0.5 text-[10px] ${
                r.status === 'completed' ? 'bg-blue-50 text-blue-700' : 'bg-red-50 text-red-600'
              }`}>
                {r.tool_code}{r.status !== 'completed' ? ' 실패' : ''}
              </span>
            ))}
          </div>
        )}
        {toolRuns && toolRuns.some((r) => r.status === 'completed' && r.result_json) && (
          <div className="mt-2 space-y-2">
            {toolRuns
              .filter((r) => r.status === 'completed' && r.result_json)
              .map((r) => (
                <ToolResultView key={r.id} envelope={r.result_json as unknown as ToolResultEnvelope} />
              ))}
          </div>
        )}
        {meta.period_labels && meta.period_labels.length > 0 && (
          <p className="mt-1 text-[10px] text-slate-400">조회 기간: {meta.period_labels.join(', ')}</p>
        )}
        {meta.source_links && meta.source_links.length > 0 && (
          <div className="mt-2 flex flex-wrap gap-2 border-t border-slate-100 pt-2">
            {meta.source_links.map((link) => (
              <Link key={link.path} to={link.path} className="text-xs text-blue-600 underline hover:text-blue-800">
                {link.label}에서 확인 →
              </Link>
            ))}
          </div>
        )}
        {failed && (
          <div className="mt-2 flex items-center gap-2">
            <span className="text-xs text-red-600">{STATUS_LABELS[msg.status]}</span>
            <Button variant="secondary" className="px-2 py-1 text-xs" disabled={retrying} onClick={() => onRetry(msg.id)}>
              재시도
            </Button>
          </div>
        )}
      </div>
    </div>
  )
}

function ProviderStatusCard({ query }: { query: ReturnType<typeof useQuery> }) {
  const data = query.data as import('@/api/assistant').AssistantProviderStatus | undefined
  if (query.isLoading) return <Card><Spinner /></Card>
  if (query.isError) return <ErrorState error={query.error} onRetry={() => query.refetch()} />
  if (!data) return null
  return (
    <div className="grid gap-3 md:grid-cols-4">
      <Card>
        <p className="text-xs text-slate-500">AI Provider</p>
        <p className="mt-1 text-sm font-semibold text-slate-800">{data.provider} · {data.model}</p>
      </Card>
      <Card>
        <p className="text-xs text-slate-500">연결 상태</p>
        <p className={`mt-1 text-sm font-semibold ${data.available ? 'text-emerald-600' : 'text-amber-600'}`}>
          {data.available ? '사용 가능' : '자연어 기능 준비 중'}
        </p>
        {!data.available && data.unavailable_reason && <p className="mt-1 text-xs text-slate-400">{data.unavailable_reason}</p>}
      </Card>
      <Card>
        <p className="text-xs text-slate-500">비서 프롬프트 버전</p>
        <p className="mt-1 font-mono text-sm font-semibold text-slate-800">{data.prompt_version}</p>
      </Card>
      <Card>
        <p className="text-xs text-slate-500">문맥 제한</p>
        <p className="mt-1 text-sm font-semibold text-slate-800">
          최근 {data.max_context_messages}개 · 메시지당 {data.max_message_chars.toLocaleString('ko-KR')}자
        </p>
        <p className="mt-1 text-xs text-slate-400">
          동시 추론 최대 {data.max_concurrent_jobs}개 · 실행 {data.active_inferences} · 대기 {data.waiting_inferences}
        </p>
      </Card>
    </div>
  )
}

function schemaProperties(spec: AssistantToolSpec): Record<string, Record<string, unknown>> {
  const schema = spec.input_schema as { properties?: Record<string, Record<string, unknown>> }
  return schema.properties ?? {}
}

function schemaType(prop: Record<string, unknown>): string {
  if (prop.format === 'date') return 'date'
  if (prop.type) return String(prop.type)
  const anyOf = prop.anyOf as Record<string, unknown>[] | undefined
  const first = anyOf?.find((x) => x.type && x.type !== 'null')
  return String(first?.type ?? 'string')
}

function inputLabel(key: string): string {
  const labels: Record<string, string> = {
    from_date: '시작일', to_date: '종료일', query: '검색어', limit: '최대 건수', offset: '건너뛰기',
    customer_id: '거래처 ID', account_id: '계좌 ID', product_id: '상품 ID', relation: '거래 관계',
    low_stock_threshold: '재고 부족 기준', track_inventory: '재고 추적 여부', doc_category: '문서 유형',
    tag: '태그', include_completed: '완료 포함', status: '상태', id: 'ID',
  }
  return labels[key] ?? key
}

function ToolRunner({ tools, conversationId }: { tools: AssistantToolSpec[]; conversationId: number | null }) {
  const [toolCode, setToolCode] = useState(tools[0]?.code ?? '')
  const [values, setValues] = useState<Record<string, string | boolean>>({ limit: '20' })
  const [result, setResult] = useState<ToolResultEnvelope | null>(null)
  const activeToolCode = tools.some((t) => t.code === toolCode) ? toolCode : tools[0]?.code ?? ''
  const spec = tools.find((t) => t.code === activeToolCode)
  const props = spec ? schemaProperties(spec) : {}
  const keys = Object.keys(props).filter((k) => k !== 'offset')

  const executeMutation = useMutation({
    mutationFn: () => {
      const payload: Record<string, unknown> = {}
      for (const key of Object.keys(props)) {
        const raw = values[key]
        if (raw === undefined || raw === '') continue
        const type = schemaType(props[key])
        if (type === 'boolean') payload[key] = raw === true || raw === 'true'
        else if (type === 'integer' || type === 'number') payload[key] = Number(raw)
        else payload[key] = raw
      }
      return executeAssistantTool({
        tool_code: spec!.code,
        input: payload,
        ...(conversationId ? { conversation_id: conversationId } : {}),
      })
    },
    onSuccess: (resp) => setResult(resp.result),
  })

  if (!spec) return null

  return (
    <div className="space-y-4">
      <div className="grid gap-3 lg:grid-cols-[280px_minmax(0,1fr)]">
        <Field label="조회 도구">
          <Select value={activeToolCode} onChange={(e) => { setToolCode(e.target.value); setResult(null) }}>
            {tools.map((tool) => <option key={tool.code} value={tool.code}>{tool.name}</option>)}
          </Select>
        </Field>
        <div className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600">
          <div className="font-medium text-slate-700">{spec.description}</div>
          <div className="mt-1 text-xs text-slate-400">
            모듈 {spec.module_code} · 최대 {spec.max_rows}건 · 읽기 전용 · {spec.domain}
          </div>
        </div>
      </div>

      {keys.length > 0 && (
        <div className="grid gap-3 md:grid-cols-3">
          {keys.map((key) => {
            const prop = props[key]
            const type = schemaType(prop)
            if (type === 'boolean') {
              return (
                <label key={key} className="flex items-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-sm text-slate-600">
                  <input
                    type="checkbox"
                    checked={values[key] === true || values[key] === 'true'}
                    onChange={(e) => setValues((v) => ({ ...v, [key]: e.target.checked }))}
                  />
                  {inputLabel(key)}
                </label>
              )
            }
            if (key === 'relation') {
              return (
                <Field key={key} label={inputLabel(key)}>
                  <Select value={String(values[key] ?? '')} onChange={(e) => setValues((v) => ({ ...v, [key]: e.target.value }))}>
                    <option value="">전체</option>
                    <option value="customer">고객</option>
                    <option value="supplier">공급처</option>
                    <option value="both">겸용</option>
                  </Select>
                </Field>
              )
            }
            if (key === 'track_inventory') {
              return (
                <Field key={key} label={inputLabel(key)}>
                  <Select value={String(values[key] ?? '')} onChange={(e) => setValues((v) => ({ ...v, [key]: e.target.value }))}>
                    <option value="">전체</option>
                    <option value="true">재고 추적 상품</option>
                    <option value="false">서비스/비추적 상품</option>
                  </Select>
                </Field>
              )
            }
            return (
              <Field key={key} label={inputLabel(key)}>
                <Input
                  type={type === 'date' ? 'date' : type === 'integer' || type === 'number' ? 'number' : 'text'}
                  value={String(values[key] ?? '')}
                  onChange={(e) => setValues((v) => ({ ...v, [key]: e.target.value }))}
                  min={type === 'integer' || type === 'number' ? 0 : undefined}
                  max={key === 'limit' ? spec.max_rows : undefined}
                />
              </Field>
            )
          })}
        </div>
      )}

      <div className="flex items-center gap-2">
        <Button onClick={() => executeMutation.mutate()} disabled={executeMutation.isPending}>
          {executeMutation.isPending ? '조회 중…' : '읽기 전용 조회 실행'}
        </Button>
        <span className="text-xs text-slate-400">
          SQL/테이블/임의 함수/외부 URL은 입력할 수 없습니다. 서버에 등록된 도구만 실행됩니다.
        </span>
      </div>
      {executeMutation.isError && <ErrorState error={executeMutation.error} />}
      {executeMutation.isPending && <Spinner />}
      {result && <ToolResultCard result={result} />}
    </div>
  )
}

function isMoneyKey(key: string) {
  return /amount|total|income|expense|balance|price|cost|receivable/i.test(key)
}

function displayScalar(key: string, value: unknown): string {
  if (value === null || value === undefined) return '-'
  if (typeof value === 'boolean') return value ? '예' : '아니오'
  if (typeof value === 'number') return isMoneyKey(key) ? formatKRW(value) : value.toLocaleString('ko-KR')
  if (typeof value === 'string') {
    if (/^\d{4}-\d{2}-\d{2}T/.test(value)) return formatDateTime(value)
    return value
  }
  return String(value)
}

function objectRows(value: unknown[]): Record<string, unknown>[] | null {
  if (!value.length || !value.every((x) => x && typeof x === 'object' && !Array.isArray(x))) return null
  return value as Record<string, unknown>[]
}

function DataValue({ name, value, depth = 0 }: { name: string; value: unknown; depth?: number }) {
  if (Array.isArray(value)) {
    const rows = objectRows(value)
    if (rows) {
      const columns = Array.from(rows.reduce((set, row) => {
        Object.keys(row).slice(0, 8).forEach((key) => set.add(key))
        return set
      }, new Set<string>())).slice(0, 6).map((key) => ({
        key,
        label: key,
        render: (row: Record<string, unknown>) => {
          const cell = row[key]
          if (cell && typeof cell === 'object') return Array.isArray(cell) ? `${cell.length}건` : '객체'
          return displayScalar(key, cell)
        },
      }))
      return (
        <div>
          <div className="mb-2 text-xs font-medium text-slate-500">{name} · {value.length}건</div>
          <DataTable columns={columns} rows={rows.slice(0, 8)} empty="데이터가 없습니다" />
          {rows.length > 8 && <p className="mt-1 text-xs text-slate-400">상위 8건만 표시했습니다.</p>}
        </div>
      )
    }
    return (
      <div className="rounded-lg bg-slate-50 px-3 py-2 text-sm text-slate-600">
        <span className="mr-2 text-xs font-medium text-slate-500">{name}</span>
        {value.length ? value.map((x) => displayScalar(name, x)).join(', ') : '데이터 없음'}
      </div>
    )
  }
  if (value && typeof value === 'object') {
    const entries = Object.entries(value as Record<string, unknown>)
    if (!entries.length) return <EmptyState message={`${name} 데이터가 없습니다`} />
    return (
      <div className={`${depth ? 'mt-2 border-l-2 border-slate-100 pl-3' : ''} space-y-2`}>
        {depth === 0 && <div className="text-xs font-medium text-slate-500">{name}</div>}
        {entries.map(([key, child]) => {
          if (child && typeof child === 'object') return <DataValue key={key} name={key} value={child} depth={depth + 1} />
          return (
            <div key={key} className="flex items-start justify-between gap-4 rounded-lg bg-slate-50 px-3 py-2 text-sm">
              <span className="text-slate-500">{key}</span>
              <span className="break-all text-right font-medium text-slate-700">{displayScalar(key, child)}</span>
            </div>
          )
        })}
      </div>
    )
  }
  return (
    <div className="rounded-lg bg-slate-50 px-3 py-2 text-sm">
      <span className="mr-2 text-slate-500">{name}</span>
      <span className="font-medium text-slate-700">{displayScalar(name, value)}</span>
    </div>
  )
}

function ToolResultCard({ result }: { result: ToolResultEnvelope }) {
  return (
    <div className="rounded-xl border border-emerald-200 bg-emerald-50/40 p-4">
      <div className="mb-3 flex flex-wrap items-center gap-2">
        <StatusBadge status={result.empty ? 'inactive' : 'completed'} />
        <span className="text-sm font-semibold text-slate-800">{result.tool_code}</span>
        <span className="text-xs text-slate-500">조회 시각 {formatDateTime(result.queried_at)}</span>
        <span className="text-xs text-slate-500">통화 {result.currency}</span>
      </div>

      <div className="mb-3 grid gap-2 text-xs text-slate-600 md:grid-cols-4">
        <div className="rounded-lg bg-white px-3 py-2">
          기간: {result.period.from_date ?? '전체'} ~ {result.period.to_date ?? '전체'}
        </div>
        <div className="rounded-lg bg-white px-3 py-2">전체 {result.total_count.toLocaleString('ko-KR')}건</div>
        <div className="rounded-lg bg-white px-3 py-2">반환 {result.returned_count.toLocaleString('ko-KR')}건</div>
        <div className="rounded-lg bg-white px-3 py-2">{result.limited ? '제한 적용됨' : '제한 없음'}</div>
      </div>

      <div className="mb-3 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-700">
        <span className="font-medium">집계 기준:</span> {result.aggregation_basis}
      </div>

      {result.empty ? <EmptyState message="조회 결과가 없습니다. 조회 기간과 필터를 확인해주세요." /> : (
        <div className="space-y-4 rounded-lg border border-slate-200 bg-white p-4">
          {Object.entries(result.data).map(([key, value]) => (
            <DataValue key={key} name={key} value={value} />
          ))}
        </div>
      )}

      {result.source_links.length > 0 && (
        <div className="mt-3 flex flex-wrap gap-2">
          {result.source_links.map((link) => (
            <Link key={link.path + link.label} to={link.path} className="rounded-lg border border-blue-200 bg-white px-3 py-1.5 text-xs text-blue-600 hover:bg-blue-50">
              {link.label}에서 원본 확인
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}
