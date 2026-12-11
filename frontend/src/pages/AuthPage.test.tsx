/** AuthPage — 로그인/회원가입 렌더링, 실패 한국어 안내, 입력 검증, 성공 시 /app 이동. */
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { MockServer } from '@/test/mock-server'
import { useAuthStore } from '@/stores/useAuthStore'
import { AuthPage } from './AuthPage'

function renderAuth() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={qc}>
      <MemoryRouter initialEntries={['/']}>
        <Routes>
          <Route path="/" element={<AuthPage />} />
          <Route path="/app" element={<div>앱 홈</div>} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

const server = new MockServer()

describe('AuthPage', () => {
  beforeEach(() => {
    server.install()
    localStorage.clear()
    useAuthStore.setState({ accessToken: null, refreshToken: null, user: null })
  })
  afterEach(() => server.restore())

  it('로그인 폼이 렌더링된다', () => {
    renderAuth()
    expect(screen.getByText('AI ERP Platform')).toBeInTheDocument()
    expect(screen.getByLabelText('이메일')).toBeInTheDocument()
    expect(screen.getByLabelText('비밀번호 (8자 이상)', { exact: true })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '로그인' })).toBeInTheDocument()
  })

  it('비밀번호 표시 토글이 type을 전환한다', async () => {
    renderAuth()
    const pw = screen.getByLabelText('비밀번호 (8자 이상)', { exact: true }) as HTMLInputElement
    expect(pw.type).toBe('password')
    await userEvent.click(screen.getByLabelText('비밀번호 표시'))
    expect(pw.type).toBe('text')
    await userEvent.click(screen.getByLabelText('비밀번호 숨기기'))
    expect(pw.type).toBe('password')
  })

  it('잘못된 이메일 형식은 로그인 버튼을 비활성화한다', async () => {
    renderAuth()
    await userEvent.type(screen.getByLabelText('이메일'), 'not-an-email')
    await userEvent.type(screen.getByLabelText('비밀번호 (8자 이상)', { exact: true }), 'password123')
    expect(screen.getByRole('button', { name: '로그인' })).toBeDisabled()
    expect(screen.getByText('올바른 이메일 형식이 아닙니다.')).toBeInTheDocument()
    expect(server.count('/auth/login')).toBe(0)
  })

  it('로그인 실패 시 한국어 오류를 표시한다', async () => {
    server.on('/auth/login', 'POST', 401, { detail: 'bad', code: 'INVALID_CREDENTIALS' })
    renderAuth()
    await userEvent.type(screen.getByLabelText('이메일'), 'a@b.com')
    await userEvent.type(screen.getByLabelText('비밀번호 (8자 이상)', { exact: true }), 'password123')
    await userEvent.click(screen.getByRole('button', { name: '로그인' }))
    expect(await screen.findByText('이메일 또는 비밀번호가 올바르지 않습니다.')).toBeInTheDocument()
  })

  it('로그인 성공 시 토큰을 저장하고 /app으로 이동한다', async () => {
    server.on('/auth/login', 'POST', 200, { access_token: 'at', refresh_token: 'rt', token_type: 'bearer' })
    server.on('/auth/me', 'GET', 200, {
      id: 1, email: 'a@b.com', display_name: '테스트', status: 'active',
      workspaces: [{ id: 1, name: '개인 공간', type: 'PERSONAL', role: 'owner' }],
    })
    renderAuth()
    await userEvent.type(screen.getByLabelText('이메일'), 'a@b.com')
    await userEvent.type(screen.getByLabelText('비밀번호 (8자 이상)', { exact: true }), 'password123')
    await userEvent.click(screen.getByRole('button', { name: '로그인' }))

    expect(await screen.findByText('앱 홈')).toBeInTheDocument()
    expect(useAuthStore.getState().accessToken).toBe('at')
  })

  it('회원가입 화면 전환 및 비밀번호 불일치 검증', async () => {
    renderAuth()
    await userEvent.click(screen.getByRole('button', { name: '회원가입' }))
    expect(screen.getByLabelText('이름(표시명)')).toBeInTheDocument()

    await userEvent.type(screen.getByLabelText('이메일'), 'a@b.com')
    await userEvent.type(screen.getByLabelText('이름(표시명)'), '테스터')
    await userEvent.type(screen.getByLabelText(/^비밀번호 \(8자 이상\)$/), 'password123')
    await userEvent.type(screen.getByLabelText('비밀번호 확인'), 'different123')

    expect(screen.getByText('비밀번호가 일치하지 않습니다.')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: '회원가입' })).toBeDisabled()
    expect(server.count('/auth/register')).toBe(0)
  })

  it('회원가입 성공 시 자동 로그인 후 /app으로 이동한다', async () => {
    server.on('/auth/register', 'POST', 201, {
      id: 1, email: 'a@b.com', display_name: '테스터', status: 'active',
      workspaces: [{ id: 1, name: '개인 공간', type: 'PERSONAL', role: 'owner' }],
    })
    server.on('/auth/login', 'POST', 200, { access_token: 'at', refresh_token: 'rt', token_type: 'bearer' })
    renderAuth()
    await userEvent.click(screen.getByRole('button', { name: '회원가입' }))

    await userEvent.type(screen.getByLabelText('이메일'), 'a@b.com')
    await userEvent.type(screen.getByLabelText('이름(표시명)'), '테스터')
    await userEvent.type(screen.getByLabelText(/^비밀번호 \(8자 이상\)$/), 'password123')
    await userEvent.type(screen.getByLabelText('비밀번호 확인'), 'password123')
    await userEvent.click(screen.getByRole('button', { name: '회원가입' }))

    expect(await screen.findByText('앱 홈')).toBeInTheDocument()
    await waitFor(() => expect(useAuthStore.getState().user?.display_name).toBe('테스터'))
  })

  it('중복 이메일 오류를 한국어로 표시한다', async () => {
    server.on('/auth/register', 'POST', 409, { detail: 'conflict', code: 'AUTH_CONFLICT' })
    renderAuth()
    await userEvent.click(screen.getByRole('button', { name: '회원가입' }))

    await userEvent.type(screen.getByLabelText('이메일'), 'a@b.com')
    await userEvent.type(screen.getByLabelText('이름(표시명)'), '테스터')
    await userEvent.type(screen.getByLabelText(/^비밀번호 \(8자 이상\)$/), 'password123')
    await userEvent.type(screen.getByLabelText('비밀번호 확인'), 'password123')
    await userEvent.click(screen.getByRole('button', { name: '회원가입' }))

    expect(await screen.findByText('이미 가입된 이메일입니다.')).toBeInTheDocument()
  })
})
