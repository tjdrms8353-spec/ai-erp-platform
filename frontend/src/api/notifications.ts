import { apiFetch } from './client'

export interface AppNotification {
  id: number
  type: string
  title: string
  body: string | null
  link: string | null
  source_type: string | null
  source_id: number | null
  read_at: string | null
  created_at: string | null
}

export interface NotificationList {
  items: AppNotification[]
  unread_count: number
}

export function listNotifications(limit = 20): Promise<NotificationList> {
  return apiFetch(`/api/v1/notifications?limit=${limit}`)
}

export function markNotificationRead(id: number): Promise<AppNotification> {
  return apiFetch(`/api/v1/notifications/${id}/read`, { method: 'POST' })
}

export function markAllNotificationsRead(): Promise<{ updated: number }> {
  return apiFetch('/api/v1/notifications/read-all', { method: 'POST' })
}
