/** apiFetch — 토큰 주입, X-Workspace-Id, 401 갱신 single-flight, 오류 한국어. */
import { beforeEach, describe, expect, it, vi } from 'vitest'

import { apiFetch } from './client'
import { ApiError } from './errors'
import { useAuthStore } from '@/stores/useAuthStore'
import { useWorkspaceStore } from '@/stores/useWorkspaceStore'

function mockResponse(status: number, body: unknown) {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

describe('apiFetch', () => {
  const fetchMock = vi.fn()

  beforeEach(() => {
    fetchMock.mockReset()
    vi.stubGlobal('fetch', fetchMock)
    localStorage.clear()
    useAuthStore.setState({ accessToken: null, refreshToken: null, user: null })
    useWorkspaceStore.setState({ currentWorkspaceId: null })
  })

  it('Authorization과 X-Workspace-Id 헤더를 자동 주입한다', async () => {
    useAuthStore.setState({ accessToken: 'access-1', refreshToken: 'refresh-1' })
    useWorkspaceStore.setState({ currentWorkspaceId: 42 })
    fetchMock.mockResolvedValueOnce(mockResponse(200, { ok: true }))

    await apiFetch('/api/v1/health')

    const init = fetchMock.mock.calls[0][1] as RequestInit
    const headers = init.headers as Record<string, string>
    expect(headers.Authorization).toBe('Bearer access-1')
    expect(headers['X-Workspace-Id']).toBe('42')
  })

  it('skipAuth 요청에는 토큰을 붙이지 않는다', async () => {
    useAuthStore.setState({ accessToken: 'access-1', refreshToken: 'refresh-1' })
    fetchMock.mockResolvedValueOnce(mockResponse(200, {}))

    await apiFetch('/api/v1/auth/login', { skipAuth: true })

    const init = fetchMock.mock.calls[0][1] as RequestInit
    expect((init.headers as Record<string, string>).Authorization).toBeUndefined()
  })

  it('401이면 refresh 후 원요청을 재시도한다', async () => {
    useAuthStore.setState({ accessToken: 'old-access', refreshToken: 'refresh-1' })
    fetchMock
      .mockResolvedValueOnce(mockResponse(401, { detail: 'expired', code: 'TOKEN_EXPIRED' }))
      .mockResolvedValueOnce(mockResponse(200, { access_token: 'new-access', refresh_token: 'new-refresh', token_type: 'bearer' }))
      .mockResolvedValueOnce(mockResponse(200, { data: 'ok' }))

    const result = await apiFetch<{ data: string }>('/api/v1/accounts')

    expect(result.data).toBe('ok')
    expect(useAuthStore.getState().accessToken).toBe('new-access')
    expect(useAuthStore.getState().refreshToken).toBe('new-refresh')
    // 재시도 요청은 새 토큰을 사용
    const retryInit = fetchMock.mock.calls[2][1] as RequestInit
    expect((retryInit.headers as Record<string, string>).Authorization).toBe('Bearer new-access')
  })

  it('동시 401 요청은 refresh를 한 번만 호출한다 (single-flight)', async () => {
    useAuthStore.setState({ accessToken: 'old-access', refreshToken: 'refresh-1' })

    let refreshCalls = 0
    fetchMock.mockImplementation(async (url: string) => {
      if (url.includes('/auth/refresh')) {
        refreshCalls += 1
        await new Promise((r) => setTimeout(r, 20))
        return mockResponse(200, { access_token: 'new-access', refresh_token: 'new-refresh', token_type: 'bearer' })
      }
      const calls = fetchMock.mock.calls.filter(([u]) => !String(u).includes('/auth/refresh')).length
      // 첫 번째 파동: 401 / 이후: 200
      return useAuthStore.getState().accessToken === 'new-access'
        ? mockResponse(200, { data: `ok-${calls}` })
        : mockResponse(401, { detail: 'expired', code: 'TOKEN_EXPIRED' })
    })

    const [r1, r2, r3] = await Promise.all([
      apiFetch<{ data: string }>('/api/v1/a'),
      apiFetch<{ data: string }>('/api/v1/b'),
      apiFetch<{ data: string }>('/api/v1/c'),
    ])

    expect(refreshCalls).toBe(1)
    expect(r1.data).toContain('ok')
    expect(r2.data).toContain('ok')
    expect(r3.data).toContain('ok')
  })

  it('refresh 실패 시 인증 정보를 제거하고 401 오류를 던진다', async () => {
    useAuthStore.setState({ accessToken: 'old-access', refreshToken: 'refresh-1' })
    fetchMock
      .mockResolvedValueOnce(mockResponse(401, { detail: 'expired' }))
      .mockResolvedValueOnce(mockResponse(401, { detail: 'refresh invalid' }))

    await expect(apiFetch('/api/v1/accounts')).rejects.toMatchObject({ status: 401, code: 'UNAUTHORIZED' })
    expect(useAuthStore.getState().accessToken).toBeNull()
  })

  it('오류 코드를 한국어 메시지로 변환한다', async () => {
    useAuthStore.setState({ accessToken: 'access-1' })
    fetchMock.mockResolvedValueOnce(mockResponse(403, { detail: 'no permission', code: 'MODULE_DISABLED' }))

    try {
      await apiFetch('/api/v1/sales')
      expect.unreachable()
    } catch (e) {
      expect(e).toBeInstanceOf(ApiError)
      expect((e as ApiError).message).toBe('비활성화된 모듈입니다. 워크스페이스 설정에서 모듈을 확인해주세요.')
    }
  })

  it('네트워크 단절 시 한국어 안내를 던진다', async () => {
    useAuthStore.setState({ accessToken: 'access-1' })
    fetchMock.mockRejectedValueOnce(new TypeError('fetch failed'))

    await expect(apiFetch('/api/v1/accounts')).rejects.toMatchObject({
      code: 'NETWORK_ERROR',
      message: '서버에 연결할 수 없습니다. 네트워크 상태를 확인해주세요.',
    })
  })

  it('인증 헤더가 없어도 skipAuth 아닌 요청은 보낼 수 있다(공개 엔드포인트용)', async () => {
    fetchMock.mockResolvedValueOnce(mockResponse(200, { status: 'ok' }))
    const r = await apiFetch<{ status: string }>('/api/v1/health')
    expect(r.status).toBe('ok')
  })
})
