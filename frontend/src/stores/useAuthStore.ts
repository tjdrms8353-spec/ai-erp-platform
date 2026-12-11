import { create } from 'zustand'
import { persist } from 'zustand/middleware'

import type { TokenResponse, UserResponse } from '@/api/auth'

/** 인증 상태 — 토큰과 사용자 정보를 localStorage에 유지한다. */
interface AuthState {
  accessToken: string | null
  refreshToken: string | null
  user: UserResponse | null
  setTokens: (tokens: TokenResponse) => void
  setUser: (user: UserResponse) => void
  clear: () => void
}

export const useAuthStore = create<AuthState>()(
  persist(
    (set) => ({
      accessToken: null,
      refreshToken: null,
      user: null,
      setTokens: (tokens) =>
        set({ accessToken: tokens.access_token, refreshToken: tokens.refresh_token }),
      setUser: (user) => set({ user }),
      clear: () => set({ accessToken: null, refreshToken: null, user: null }),
    }),
    { name: 'ai-erp-auth' },
  ),
)
