import { apiFetch } from './client'

export interface WorkspaceBrief {
  id: number
  name: string
  type: 'PERSONAL' | 'SOLE_PROPRIETOR' | 'COMPANY'
  role: 'owner' | 'admin' | 'member' | 'viewer'
}

export interface UserResponse {
  id: number
  email: string
  display_name: string
  status: string
  workspaces: WorkspaceBrief[]
  is_demo?: boolean
}

export interface TokenResponse {
  access_token: string
  refresh_token: string
  token_type: string
}

export interface RegisterRequest {
  email: string
  password: string
  display_name: string
  workspace_type?: 'PERSONAL' | 'SOLE_PROPRIETOR' | 'COMPANY'
  workspace_name?: string
}

export function register(req: RegisterRequest): Promise<UserResponse> {
  return apiFetch<UserResponse>('/api/v1/auth/register', {
    method: 'POST',
    body: JSON.stringify(req),
    skipAuth: true,
  })
}

export function login(email: string, password: string): Promise<TokenResponse> {
  return apiFetch<TokenResponse>('/api/v1/auth/login', {
    method: 'POST',
    body: JSON.stringify({ email, password }),
    skipAuth: true,
  })
}

export function refreshTokens(refreshToken: string): Promise<TokenResponse> {
  return apiFetch<TokenResponse>('/api/v1/auth/refresh', {
    method: 'POST',
    body: JSON.stringify({ refresh_token: refreshToken }),
    skipAuth: true,
  })
}

export function changePassword(currentPassword: string, newPassword: string): Promise<void> {
  return apiFetch<void>('/api/v1/auth/password', {
    method: 'POST',
    body: JSON.stringify({ current_password: currentPassword, new_password: newPassword }),
  })
}

export function logout(accessToken: string): Promise<void> {
  return apiFetch<void>('/api/v1/auth/logout', {
    method: 'POST',
    headers: { Authorization: `Bearer ${accessToken}` },
  })
}

export function getMe(accessToken: string): Promise<UserResponse> {
  return apiFetch<UserResponse>('/api/v1/auth/me', {
    headers: { Authorization: `Bearer ${accessToken}` },
  })
}
