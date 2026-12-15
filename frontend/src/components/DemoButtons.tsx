import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useNavigate } from 'react-router-dom'

import { getMe } from '@/api/auth'
import { demoLogin, DEMO_TYPE_LABEL, type DemoType } from '@/api/demo'
import { ApiError } from '@/api/errors'
import { useAuthStore } from '@/stores/useAuthStore'

/** 원클릭 데모 로그인 버튼 3종 — 별도 인증정보 입력 없이 체험 환경으로 진입. */
export function DemoButtons({ compact = false }: { compact?: boolean }) {
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { setTokens, setUser } = useAuthStore()
  const [selected, setSelected] = useState<DemoType | null>(null)

  const mutation = useMutation({
    mutationFn: (type: DemoType) => demoLogin(type),
    onSuccess: async (tokens) => {
      setTokens(tokens)
      // 기존 캐시 제거 — 이전 사용자 데이터가 데모 환경에 섞이지 않도록
      queryClient.clear()
      const me = await getMe(tokens.access_token)
      setUser(me)
      navigate('/app', { replace: true })
    },
  })

  const start = (type: DemoType) => {
    setSelected(type)
    mutation.mutate(type)
  }

  const types: { type: DemoType; desc: string }[] = [
    { type: 'personal', desc: '계좌·수입지출·일정 관리' },
    { type: 'business', desc: '거래처·매출·재고 관리' },
    { type: 'company', desc: '구성원·권한·업무 자동화' },
  ]

  return (
    <div className="w-full">
      <div className={compact ? 'grid grid-cols-1 gap-2 sm:grid-cols-3' : 'grid grid-cols-1 gap-3 sm:grid-cols-3'}>
        {types.map(({ type, desc }) => (
          <button
            key={type}
            type="button"
            disabled={mutation.isPending}
            onClick={() => start(type)}
            className="group rounded-xl border border-blue-200 bg-white px-4 py-3 text-left shadow-sm transition hover:border-blue-400 hover:shadow disabled:opacity-50"
          >
            <span className="block text-sm font-semibold text-slate-800">
              {mutation.isPending && selected === type ? '준비 중…' : `${DEMO_TYPE_LABEL[type]} 데모`}
            </span>
            {!compact && <span className="mt-1 block text-xs text-slate-500">{desc}</span>}
          </button>
        ))}
      </div>
      {mutation.isPending && (
        <p className="mt-3 text-center text-xs text-slate-500" role="status">
          데모 환경을 준비하고 있습니다. 무료 서버는 첫 접속 시 최대 1분 정도 걸릴 수 있습니다…
        </p>
      )}
      {mutation.error && (
        <p className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-600" role="alert">
          {mutation.error instanceof ApiError ? mutation.error.message : '데모를 시작하지 못했습니다. 잠시 후 다시 시도해주세요'}
        </p>
      )}
    </div>
  )
}
