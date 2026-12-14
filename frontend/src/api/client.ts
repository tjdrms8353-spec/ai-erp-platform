import { env } from '@/lib/env'
import { useAuthStore } from '@/stores/useAuthStore'
import { useWorkspaceStore } from '@/stores/useWorkspaceStore'
import { ApiError, apiErrorMessage } from './errors'

/**
 * API 요청 기본 클라이언트.
 * - base URL: 환경변수 VITE_API_BASE_URL
 * - Authorization / X-Workspace-Id 헤더는 스토어에서 자동 주입
 * - 401 응답 시 refresh 토큰으로 1회 갱신 후 원요청 재시도
 *   (동시 401은 단일 refresh Promise 공유 — 중복 갱신 방지)
 * - 갱신 실패 시 인증 상태 제거 후 로그인으로 이동
 * - 공통 오류 형식 { detail, code }를 ApiError로 변환
 */

// Render 무료 서버 콜드 스타트(최대 50초대)를 고려한 여유 있는 타임아웃
const TIMEOUT_MS = 60_000

let refreshPromise: Promise<boolean> | null = null

/** refresh 토큰으로 access 갱신 — 동시 호출은 같은 Promise를 공유한다. */
function tryRefresh(): Promise<boolean> {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      const { refreshToken, setTokens } = useAuthStore.getState()
      if (!refreshToken) return false
      try {
        const res = await fetch(`${env.apiBaseUrl}/api/v1/auth/refresh`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ refresh_token: refreshToken }),
        })
        if (!res.ok) return false
        const tokens = await res.json()
        setTokens(tokens)
        return true
      } catch {
        return false
      }
    })().finally(() => {
      refreshPromise = null
    })
  }
  return refreshPromise
}

function handleAuthFailure() {
  useAuthStore.getState().clear()
  useWorkspaceStore.getState().setCurrentWorkspace(null)
  if (window.location.pathname !== '/') {
    window.location.assign('/')
  }
}

interface ApiFetchOptions extends RequestInit {
  /** 인증 없이 호출하는 엔드포인트(login/register/refresh)는 true로 스킵 */
  skipAuth?: boolean
}

export async function apiFetch<T>(path: string, init?: ApiFetchOptions): Promise<T> {
  const doFetch = async (): Promise<Response> => {
    const headers: Record<string, string> = {
      // FormData 업로드는 브라우저가 multipart boundary를 자동 생성 — Content-Type 수동 지정 금지
      ...(init?.body instanceof FormData ? {} : { 'Content-Type': 'application/json' }),
      ...(init?.headers as Record<string, string> | undefined),
    }
    if (!init?.skipAuth) {
      const { accessToken } = useAuthStore.getState()
      if (accessToken) headers.Authorization = `Bearer ${accessToken}`
      const wsId = useWorkspaceStore.getState().currentWorkspaceId
      if (wsId) headers['X-Workspace-Id'] = String(wsId)
    }
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), TIMEOUT_MS)
    try {
      return await fetch(`${env.apiBaseUrl}${path}`, {
        ...init,
        headers,
        signal: init?.signal ?? controller.signal,
      })
    } finally {
      clearTimeout(timer)
    }
  }

  let res: Response
  try {
    res = await doFetch()
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') {
      throw new ApiError(0, 'TIMEOUT', '요청 시간이 초과되었습니다. 잠시 후 다시 시도해주세요.')
    }
    throw new ApiError(0, 'NETWORK_ERROR', '서버에 연결할 수 없습니다. 네트워크 상태를 확인해주세요.')
  }

  // 401 → refresh 갱신 후 1회 재시도
  if (res.status === 401 && !init?.skipAuth) {
    const ok = await tryRefresh()
    if (!ok) {
      handleAuthFailure()
      throw new ApiError(401, 'UNAUTHORIZED', '로그인이 필요합니다')
    }
    res = await doFetch()
    if (res.status === 401) {
      handleAuthFailure()
      throw new ApiError(401, 'UNAUTHORIZED', '로그인이 필요합니다')
    }
  }

  if (!res.ok) {
    let code = 'HTTP_ERROR'
    let detail = res.statusText
    try {
      const body = await res.json()
      code = body.code ?? code
      detail = body.detail ?? detail
    } catch {
      // JSON이 아닌 오류 응답은 statusText 사용
    }
    throw new ApiError(res.status, code, apiErrorMessage(res.status, code, detail))
  }

  if (res.status === 204) return undefined as T
  return res.json() as Promise<T>
}
