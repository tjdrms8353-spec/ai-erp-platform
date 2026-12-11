import { apiFetch } from './client'

export interface AppHealthResponse {
  status: string
  app: string
  env: string
}

export interface DbHealthResponse extends AppHealthResponse {
  db: 'connected' | 'disconnected'
  db_kind: 'sqlite' | 'mysql'
}

/** 백엔드 애플리케이션 상태 확인. */
export function getHealth(): Promise<AppHealthResponse> {
  return apiFetch<AppHealthResponse>('/api/v1/health')
}

/** 백엔드 DB 연결 상태 확인 (민감정보 미포함). */
export function getDbHealth(): Promise<DbHealthResponse> {
  return apiFetch<DbHealthResponse>('/api/v1/health/db')
}
