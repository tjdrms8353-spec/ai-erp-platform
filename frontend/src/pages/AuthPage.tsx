import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { Link, Navigate, useSearchParams } from 'react-router-dom'

import { getMe, login, register } from '@/api/auth'
import { ApiError } from '@/api/errors'
import { DemoButtons } from '@/components/DemoButtons'
import { useAuthStore } from '@/stores/useAuthStore'

const inputCls =
  'w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500'
const labelCls = 'mb-1 block text-sm font-medium text-slate-700'

/** 로그인/회원가입 화면 — 로그인 성공 시 /app으로 이동. */
export function AuthPage() {
  const [params] = useSearchParams()
  const [mode, setMode] = useState<'login' | 'register'>(params.get('mode') === 'register' ? 'register' : 'login')
  const { accessToken, user } = useAuthStore()

  if (accessToken && user) return <Navigate to="/app" replace />
  if (accessToken && !user) return <MeLoader />
  return mode === 'login' ? (
    <LoginForm onSwitch={() => setMode('register')} />
  ) : (
    <RegisterForm onSwitch={() => setMode('login')} />
  )
}

function ErrorText({ error }: { error: unknown }) {
  if (!error) return null
  const msg = error instanceof ApiError ? error.message : '요청을 처리하지 못했습니다'
  return <p className="mt-3 rounded-lg bg-red-50 p-3 text-sm text-red-600" role="alert">{msg}</p>
}

function Shell({ title, children }: { title: string; children: React.ReactNode }) {
  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-50 p-8">
      <div className="w-full max-w-md rounded-xl border bg-white p-6 shadow-sm">
        <Link to="/" className="text-sm text-slate-400 hover:text-blue-600">← 서비스 소개</Link>
        <h1 className="mt-1 text-xl font-semibold text-slate-800">AI ERP Platform</h1>
        <p className="mt-1 text-sm text-slate-500">{title}</p>
        {children}
        <div className="mt-5 border-t border-slate-100 pt-4">
          <p className="mb-2 text-center text-xs text-slate-500">또는 가입 없이 바로 체험</p>
          <DemoButtons compact />
        </div>
      </div>
    </div>
  )
}

/** 비밀번호 입력 + 표시/숨기기 토글. */
function PasswordInput({
  id,
  label,
  value,
  onChange,
  minLength,
  autoComplete,
}: {
  id: string
  label: string
  value: string
  onChange: (v: string) => void
  minLength?: number
  autoComplete?: string
}) {
  const [show, setShow] = useState(false)
  return (
    <div>
      <label className={labelCls} htmlFor={id}>{label}</label>
      <div className="relative">
        <input
          id={id}
          type={show ? 'text' : 'password'}
          required
          minLength={minLength}
          autoComplete={autoComplete}
          className={`${inputCls} pr-14`}
          value={value}
          onChange={(e) => onChange(e.target.value)}
        />
        <button
          type="button"
          tabIndex={-1}
          className="absolute right-2 top-1/2 -translate-y-1/2 rounded px-2 py-1 text-xs text-slate-500 hover:text-slate-700"
          onClick={() => setShow((v) => !v)}
          aria-label={show ? '비밀번호 숨기기' : '비밀번호 표시'}
        >
          {show ? '숨기기' : '표시'}
        </button>
      </div>
    </div>
  )
}

function MeLoader() {
  const { accessToken, setUser, clear } = useAuthStore()
  useQuery({
    queryKey: ['me'],
    queryFn: async () => {
      try {
        const me = await getMe(accessToken!)
        setUser(me)
        return me
      } catch {
        clear()
        throw new Error('unauthorized')
      }
    },
    retry: false,
  })
  return (
    <Shell title="로그인 상태 확인 중...">
      <p className="mt-4 text-sm text-slate-500">사용자 정보를 불러오고 있습니다.</p>
    </Shell>
  )
}

function LoginForm({ onSwitch }: { onSwitch: () => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const { setTokens } = useAuthStore()
  const queryClient = useQueryClient()

  const mut = useMutation({
    mutationFn: () => login(email.trim(), password),
    onSuccess: (tokens) => {
      queryClient.clear()
      setTokens(tokens)
    },
  })

  const emailValid = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())
  const valid = emailValid && password.length >= 8

  return (
    <Shell title="로그인">
      <form
        className="mt-6 space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          if (valid) mut.mutate()
        }}
      >
        <div>
          <label className={labelCls} htmlFor="email">이메일</label>
          <input
            id="email" type="email" required autoComplete="email"
            className={inputCls} value={email} onChange={(e) => setEmail(e.target.value)}
          />
          {email && !emailValid && <p className="mt-1 text-xs text-red-500">올바른 이메일 형식이 아닙니다.</p>}
        </div>
        <PasswordInput
          id="password" label="비밀번호 (8자 이상)" value={password}
          onChange={setPassword} minLength={8} autoComplete="current-password"
        />
        <ErrorText error={mut.isError ? mut.error : null} />
        <button
          type="submit"
          disabled={mut.isPending || !valid}
          className="w-full rounded-lg bg-blue-600 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {mut.isPending ? '로그인 중...' : '로그인'}
        </button>
      </form>
      <p className="mt-4 text-center text-sm text-slate-500">
        계정이 없으신가요?{' '}
        <button type="button" className="text-blue-600 hover:underline" onClick={onSwitch}>
          회원가입
        </button>
      </p>
      <p className="mt-2 text-center text-xs text-slate-400">
        <Link to="/health" className="hover:underline">서버 상태 확인</Link>
      </p>
    </Shell>
  )
}

function RegisterForm({ onSwitch }: { onSwitch: () => void }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [password2, setPassword2] = useState('')
  const [name, setName] = useState('')
  const [type, setType] = useState<'PERSONAL' | 'SOLE_PROPRIETOR' | 'COMPANY'>('PERSONAL')
  const { setTokens, setUser } = useAuthStore()

  const mut = useMutation({
    mutationFn: async () => {
      const me = await register({
        email: email.trim(),
        password,
        display_name: name.trim(),
        workspace_type: type,
      })
      const tokens = await login(email.trim(), password)
      return { me, tokens }
    },
    onSuccess: ({ me, tokens }) => {
      setTokens(tokens)
      setUser(me)
    },
  })

  const emailValid = /^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())
  const pwMatch = password === password2
  const valid = emailValid && name.trim().length > 0 && password.length >= 8 && pwMatch

  return (
    <Shell title="회원가입">
      <form
        className="mt-6 space-y-4"
        onSubmit={(e) => {
          e.preventDefault()
          if (valid) mut.mutate()
        }}
      >
        <div>
          <label className={labelCls} htmlFor="r-email">이메일</label>
          <input
            id="r-email" type="email" required autoComplete="email"
            className={inputCls} value={email} onChange={(e) => setEmail(e.target.value)}
          />
          {email && !emailValid && <p className="mt-1 text-xs text-red-500">올바른 이메일 형식이 아닙니다.</p>}
        </div>
        <div>
          <label className={labelCls} htmlFor="r-name">이름(표시명)</label>
          <input id="r-name" required className={inputCls} value={name} onChange={(e) => setName(e.target.value)} />
        </div>
        <PasswordInput
          id="r-password" label="비밀번호 (8자 이상)" value={password}
          onChange={setPassword} minLength={8} autoComplete="new-password"
        />
        <div>
          <label className={labelCls} htmlFor="r-password2">비밀번호 확인</label>
          <input
            id="r-password2" type="password" required minLength={8} autoComplete="new-password"
            className={inputCls} value={password2} onChange={(e) => setPassword2(e.target.value)}
          />
          {password2 && !pwMatch && <p className="mt-1 text-xs text-red-500">비밀번호가 일치하지 않습니다.</p>}
        </div>
        <div>
          <label className={labelCls} htmlFor="r-type">계정 유형</label>
          <select id="r-type" className={inputCls} value={type} onChange={(e) => setType(e.target.value as typeof type)}>
            <option value="PERSONAL">개인</option>
            <option value="SOLE_PROPRIETOR">개인사업자</option>
            <option value="COMPANY">기업</option>
          </select>
          <p className="mt-1 text-xs text-slate-400">가입 시 해당 유형의 워크스페이스가 자동 생성됩니다.</p>
        </div>
        <ErrorText error={mut.isError ? mut.error : null} />
        <button
          type="submit"
          disabled={mut.isPending || !valid}
          className="w-full rounded-lg bg-blue-600 py-2 text-sm font-medium text-white hover:bg-blue-700 disabled:opacity-50"
        >
          {mut.isPending ? '가입 중...' : '회원가입'}
        </button>
      </form>
      <p className="mt-4 text-center text-sm text-slate-500">
        이미 계정이 있으신가요?{' '}
        <button type="button" className="text-blue-600 hover:underline" onClick={onSwitch}>
          로그인
        </button>
      </p>
    </Shell>
  )
}
