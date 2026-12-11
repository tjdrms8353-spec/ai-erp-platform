import { apiFetch } from './client'

export interface PersonalAccount {
  id: number
  name: string
  type: 'cash' | 'bank' | 'card'
  initial_balance: string
  balance: string
  is_active: boolean
  created_at: string
}

export interface BalanceSummary {
  by_type: Record<string, string>
  asset_total: string
  card_balance_total: string
}

export interface PersonalTransaction {
  id: number
  account_id: number
  account_name: string | null
  category_id: number | null
  category_name: string | null
  txn_date: string
  type: 'income' | 'expense'
  amount: string
  payment_method: string | null
  memo: string | null
  created_at: string
}

export interface PersonalTodo {
  id: number
  title: string
  due_date: string | null
  status: 'pending' | 'done'
  priority: string
  completed_at: string | null
}

export interface PersonalSchedule {
  id: number
  title: string
  start_at: string
  end_at: string | null
  all_day: boolean
}

export interface Page<T> {
  items: T[]
  total: number
  page: number
  size: number
}

export function getBalanceSummary(): Promise<BalanceSummary> {
  return apiFetch('/api/v1/accounts/balance-summary')
}

export function listAccounts(): Promise<PersonalAccount[]> {
  return apiFetch('/api/v1/accounts')
}

export function recentTransactions(limit = 5): Promise<PersonalTransaction[]> {
  return apiFetch(`/api/v1/transactions/recent?limit=${limit}`)
}

export function listTodos(status?: string, size = 5): Promise<Page<PersonalTodo>> {
  const q = status ? `&status=${status}` : ''
  return apiFetch(`/api/v1/todos?size=${size}${q}`)
}

export function listSchedules(from?: string, to?: string, size = 5): Promise<Page<PersonalSchedule>> {
  const params = new URLSearchParams({ size: String(size) })
  if (from) params.set('from', from)
  if (to) params.set('to', to)
  return apiFetch(`/api/v1/schedules?${params}`)
}

export interface PersonalCategory {
  id: number
  name: string
  type: 'income' | 'expense'
  is_system: boolean
  is_active: boolean
}

export interface PeriodSummary {
  income_total: string
  expense_total: string
  net_income: string
}

export interface CategorySpend {
  category_id: number | null
  category_name: string
  total: string
  ratio: number
}

export interface MonthlyTrend {
  month: string
  income: string
  expense: string
}

function qs(params: Record<string, string | number | undefined>) {
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== '') p.set(k, String(v))
  }
  const q = p.toString()
  return q ? `?${q}` : ''
}

/* ── 계좌 ── */
export function createAccount(body: { name: string; type?: string; initial_balance?: string }): Promise<PersonalAccount> {
  return apiFetch('/api/v1/accounts', { method: 'POST', body: JSON.stringify(body) })
}
export function updateAccount(id: number, body: { name?: string; is_active?: boolean }): Promise<PersonalAccount> {
  return apiFetch(`/api/v1/accounts/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
}
export function balanceSummary(): Promise<BalanceSummary> {
  return apiFetch('/api/v1/accounts/balance-summary')
}
export function accountTransactions(id: number, params: { page?: number; size?: number } = {}): Promise<Page<PersonalTransaction>> {
  return apiFetch(`/api/v1/accounts/${id}/transactions${qs({ page: params.page, size: params.size })}`)
}

/* ── 거래 ── */
export interface TransactionFilter {
  page?: number; size?: number; from?: string; to?: string
  type?: string; account_id?: number; category_id?: number
}
export function listTransactions(f: TransactionFilter = {}): Promise<Page<PersonalTransaction>> {
  return apiFetch(`/api/v1/transactions${qs({ page: f.page, size: f.size, from: f.from, to: f.to, type: f.type, account_id: f.account_id, category_id: f.category_id })}`)
}
export function createTransaction(body: {
  account_id: number; category_id?: number | null; txn_date: string
  type: 'income' | 'expense'; amount: string; payment_method?: string | null; memo?: string | null
}, idemKey?: string): Promise<PersonalTransaction> {
  return apiFetch('/api/v1/transactions', {
    method: 'POST', body: JSON.stringify(body),
    headers: idemKey ? { 'Idempotency-Key': idemKey } : undefined,
  })
}
export function updateTransaction(id: number, body: Partial<{
  account_id: number; category_id: number | null; txn_date: string
  type: 'income' | 'expense'; amount: string; payment_method: string | null; memo: string | null
}>): Promise<PersonalTransaction> {
  return apiFetch(`/api/v1/transactions/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
}
export function deleteTransaction(id: number): Promise<void> {
  return apiFetch(`/api/v1/transactions/${id}`, { method: 'DELETE' })
}

/* ── 카테고리 ── */
export function listCategories(): Promise<PersonalCategory[]> {
  return apiFetch('/api/v1/categories')
}
export function createCategory(body: { name: string; type: 'income' | 'expense' }): Promise<PersonalCategory> {
  return apiFetch('/api/v1/categories', { method: 'POST', body: JSON.stringify(body) })
}
export function updateCategory(id: number, body: { name?: string; is_active?: boolean }): Promise<PersonalCategory> {
  return apiFetch(`/api/v1/categories/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
}

/* ── 소비 분석 ── */
export function analyticsSummary(from: string, to: string): Promise<PeriodSummary> {
  return apiFetch(`/api/v1/analytics/summary${qs({ from, to })}`)
}
export function analyticsMonthly(months = 6): Promise<MonthlyTrend[]> {
  return apiFetch(`/api/v1/analytics/monthly${qs({ months })}`)
}
export function analyticsByCategory(from: string, to: string, type = 'expense'): Promise<CategorySpend[]> {
  return apiFetch(`/api/v1/analytics/by-category${qs({ from, to, type })}`)
}

/* ── 일정 ── */
export interface PersonalScheduleItem {
  id: number
  title: string
  description: string | null
  start_at: string
  end_at: string | null
  all_day: boolean
  memo: string | null
  created_at: string
}
export function listSchedulesFull(params: { page?: number; size?: number; from?: string; to?: string } = {}): Promise<Page<PersonalScheduleItem>> {
  return apiFetch(`/api/v1/schedules${qs({ page: params.page, size: params.size, from: params.from, to: params.to })}`)
}
export function createSchedule(body: {
  title: string; description?: string | null; start_at: string; end_at?: string | null
  all_day?: boolean; memo?: string | null
}): Promise<PersonalScheduleItem> {
  return apiFetch('/api/v1/schedules', { method: 'POST', body: JSON.stringify(body) })
}
export function updateSchedule(id: number, body: Partial<{
  title: string; description: string | null; start_at: string; end_at: string | null; all_day: boolean; memo: string | null
}>): Promise<PersonalScheduleItem> {
  return apiFetch(`/api/v1/schedules/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
}
export function deleteSchedule(id: number): Promise<void> {
  return apiFetch(`/api/v1/schedules/${id}`, { method: 'DELETE' })
}

/* ── 할 일 ── */
export interface PersonalTodoItem {
  id: number
  title: string
  description: string | null
  due_date: string | null
  status: 'pending' | 'done'
  priority: 'low' | 'normal' | 'high'
  completed_at: string | null
  created_at: string
}
export function listTodosFull(params: { page?: number; size?: number; status?: string; due_from?: string; due_to?: string } = {}): Promise<Page<PersonalTodoItem>> {
  return apiFetch(`/api/v1/todos${qs({ page: params.page, size: params.size, status: params.status, due_from: params.due_from, due_to: params.due_to })}`)
}
export function createTodo(body: {
  title: string; description?: string | null; due_date?: string | null; priority?: string
}): Promise<PersonalTodoItem> {
  return apiFetch('/api/v1/todos', { method: 'POST', body: JSON.stringify(body) })
}
export function updateTodo(id: number, body: Partial<{
  title: string; description: string | null; due_date: string | null; priority: string
}>): Promise<PersonalTodoItem> {
  return apiFetch(`/api/v1/todos/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
}
export function completeTodo(id: number): Promise<PersonalTodoItem> {
  return apiFetch(`/api/v1/todos/${id}/complete`, { method: 'POST' })
}
export function reopenTodo(id: number): Promise<PersonalTodoItem> {
  return apiFetch(`/api/v1/todos/${id}/reopen`, { method: 'POST' })
}
export function deleteTodo(id: number): Promise<void> {
  return apiFetch(`/api/v1/todos/${id}`, { method: 'DELETE' })
}

/* ── 문서함 ── */
export interface PersonalDoc {
  id: number
  file_id: number | null
  title: string
  doc_category: string | null
  doc_date: string | null
  description: string | null
  tags: string[]
  expires_at: string | null
  created_at: string
}
export function listDocuments(params: {
  page?: number; size?: number; doc_category?: string; tag?: string; from?: string; to?: string
} = {}): Promise<Page<PersonalDoc>> {
  return apiFetch(`/api/v1/documents${qs({ page: params.page, size: params.size, doc_category: params.doc_category, tag: params.tag, from: params.from, to: params.to })}`)
}
export function createDocument(body: {
  title: string; doc_category?: string | null; doc_date?: string | null
  description?: string | null; tags?: string[]; expires_at?: string | null
}): Promise<PersonalDoc> {
  return apiFetch('/api/v1/documents', { method: 'POST', body: JSON.stringify(body) })
}
export function updateDocument(id: number, body: Partial<{
  title: string; doc_category: string | null; doc_date: string | null
  description: string | null; tags: string[]; expires_at: string | null
}>): Promise<PersonalDoc> {
  return apiFetch(`/api/v1/documents/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
}
export function deleteDocument(id: number): Promise<void> {
  return apiFetch(`/api/v1/documents/${id}`, { method: 'DELETE' })
}
