import { apiFetch } from './client'
import type { TokenResponse } from './auth'

export type DemoType = 'personal' | 'business' | 'company'

export const DEMO_TYPE_LABEL: Record<DemoType, string> = {
  personal: '개인',
  business: '개인사업자',
  company: '기업',
}

/** 원클릭 데모 로그인 — 인증정보 입력 없이 방문자별 격리 데모 환경을 발급받는다. */
export function demoLogin(type: DemoType): Promise<TokenResponse> {
  return apiFetch<TokenResponse>('/api/v1/demo/login', {
    method: 'POST',
    body: JSON.stringify({ type }),
    skipAuth: true,
  })
}
