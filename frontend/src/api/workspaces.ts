import { apiFetch } from './client'

export type WorkspaceType = 'PERSONAL' | 'SOLE_PROPRIETOR' | 'COMPANY'
export type Role = 'owner' | 'admin' | 'member' | 'viewer'

export interface Workspace {
  id: number
  name: string
  type: WorkspaceType
  industry: string | null
  purpose: string | null
  settings: Record<string, unknown>
  owner_id: number
  role: Role
  member_count: number
  created_at: string
}

export interface WorkspaceCreateRequest {
  name: string
  type: WorkspaceType
  industry?: string
  purpose?: string
}

export interface WorkspaceUpdateRequest {
  name?: string
  industry?: string
  purpose?: string
  settings?: Record<string, unknown>
}

export interface Member {
  user_id: number
  email: string
  display_name: string
  role: Role
  joined_at: string
}

export interface Invite {
  id: number
  workspace_id: number
  email: string
  role: Role
  token: string
  expires_at: string
  status: 'pending' | 'accepted' | 'expired' | 'revoked'
  created_at: string
}

export interface InviteAcceptResult {
  workspace_id: number
  workspace_name: string
  role: Role
}

export interface ModuleInfo {
  module_code: string
  label: string
  enabled: boolean
  config: Record<string, unknown>
}

function auth(token: string) {
  return { Authorization: `Bearer ${token}` }
}

export function listWorkspaces(token: string): Promise<Workspace[]> {
  return apiFetch('/api/v1/workspaces', { headers: auth(token) })
}

export function createWorkspace(token: string, req: WorkspaceCreateRequest): Promise<Workspace> {
  return apiFetch('/api/v1/workspaces', {
    method: 'POST',
    headers: auth(token),
    body: JSON.stringify(req),
  })
}

export function getWorkspace(token: string, id: number): Promise<Workspace> {
  return apiFetch(`/api/v1/workspaces/${id}`, { headers: auth(token) })
}

export function updateWorkspace(token: string, id: number, req: WorkspaceUpdateRequest): Promise<Workspace> {
  return apiFetch(`/api/v1/workspaces/${id}`, {
    method: 'PATCH',
    headers: auth(token),
    body: JSON.stringify(req),
  })
}

export function listMembers(token: string, wsId: number): Promise<Member[]> {
  return apiFetch(`/api/v1/workspaces/${wsId}/members`, { headers: auth(token) })
}

export function updateMember(
  token: string,
  wsId: number,
  userId: number,
  req: { role?: Role; remove?: boolean },
): Promise<void> {
  return apiFetch(`/api/v1/workspaces/${wsId}/members/${userId}`, {
    method: 'PATCH',
    headers: auth(token),
    body: JSON.stringify(req),
  })
}

export function listInvites(token: string, wsId: number): Promise<Invite[]> {
  return apiFetch(`/api/v1/workspaces/${wsId}/invites`, { headers: auth(token) })
}

export function createInvite(token: string, wsId: number, email: string, role: Role): Promise<Invite> {
  return apiFetch(`/api/v1/workspaces/${wsId}/invites`, {
    method: 'POST',
    headers: auth(token),
    body: JSON.stringify({ email, role }),
  })
}

export function acceptInvite(token: string, inviteToken: string): Promise<InviteAcceptResult> {
  return apiFetch(`/api/v1/invites/${inviteToken}/accept`, {
    method: 'POST',
    headers: auth(token),
  })
}

export function revokeInvite(token: string, inviteId: number): Promise<void> {
  return apiFetch(`/api/v1/invites/${inviteId}`, { method: 'DELETE', headers: auth(token) })
}

export function listModules(token: string, wsId: number): Promise<ModuleInfo[]> {
  return apiFetch(`/api/v1/workspaces/${wsId}/modules`, { headers: auth(token) })
}

export function updateModule(
  token: string,
  wsId: number,
  code: string,
  enabled: boolean,
  config: Record<string, unknown> = {},
): Promise<ModuleInfo> {
  return apiFetch(`/api/v1/workspaces/${wsId}/modules/${code}`, {
    method: 'PUT',
    headers: auth(token),
    body: JSON.stringify({ enabled, config }),
  })
}
