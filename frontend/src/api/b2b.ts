import { apiFetch } from './client'
import type { Page } from './personal'

export interface InventoryItem {
  product_id: number
  sku: string
  product_name: string
  location: string
  quantity: string
}

export interface Purchase {
  id: number
  doc_no: string
  supplier_name: string | null
  status: string
  total_amount: string
  expected_date: string | null
}

export function listInventory(): Promise<InventoryItem[]> {
  return apiFetch('/api/v1/inventory')
}

export function listPendingPurchases(size = 5): Promise<Page<Purchase>> {
  return apiFetch(`/api/v1/purchases/pending?size=${size}`)
}

/* ── 거래처 ─────────────────────────────────────────── */

export interface Customer {
  id: number
  name: string
  type: 'corp' | 'individual'
  biz_no: string | null
  ceo: string | null
  email: string | null
  phone: string | null
  address: string | null
  memo: string | null
  is_active: boolean
  relation: 'customer' | 'supplier' | 'both' | null
  created_at: string
}

export interface CustomerPayload {
  name: string
  type?: string
  biz_no?: string | null
  ceo?: string | null
  email?: string | null
  phone?: string | null
  address?: string | null
  memo?: string | null
  is_active?: boolean
  relation?: 'customer' | 'supplier' | 'both' | null
}

export function listCustomers(params: { page?: number; size?: number; q?: string; is_active?: boolean; type?: string } = {}): Promise<Page<Customer>> {
  const p = new URLSearchParams()
  if (params.page) p.set('page', String(params.page))
  if (params.size) p.set('size', String(params.size))
  if (params.q) p.set('q', params.q)
  if (params.is_active !== undefined) p.set('is_active', String(params.is_active))
  if (params.type) p.set('type', params.type)
  return apiFetch(`/api/v1/customers?${p}`)
}

export function getCustomer(id: number): Promise<Customer> {
  return apiFetch(`/api/v1/customers/${id}`)
}

export function createCustomer(body: CustomerPayload): Promise<Customer> {
  return apiFetch('/api/v1/customers', { method: 'POST', body: JSON.stringify(body) })
}

export function updateCustomer(id: number, body: CustomerPayload): Promise<Customer> {
  return apiFetch(`/api/v1/customers/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
}

export function deleteCustomer(id: number): Promise<void> {
  return apiFetch(`/api/v1/customers/${id}`, { method: 'DELETE' })
}

/* ── 상품 ───────────────────────────────────────────── */

export interface Product {
  id: number
  sku: string
  name: string
  category: string | null
  unit: string | null
  price: string
  cost: string | null
  safety_stock: number
  is_active: boolean
  description: string | null
  track_inventory: boolean
  created_at: string
}

export interface ProductPayload {
  sku: string
  name: string
  category?: string | null
  unit?: string | null
  price?: string
  cost?: string | null
  safety_stock?: number
  is_active?: boolean
  description?: string | null
  track_inventory?: boolean
}

export function listProducts(params: { page?: number; size?: number; q?: string; category?: string } = {}): Promise<Page<Product>> {
  const p = new URLSearchParams()
  if (params.page) p.set('page', String(params.page))
  if (params.size) p.set('size', String(params.size))
  if (params.q) p.set('q', params.q)
  if (params.category) p.set('category', params.category)
  return apiFetch(`/api/v1/products?${p}`)
}

export function createProduct(body: ProductPayload): Promise<Product> {
  return apiFetch('/api/v1/products', { method: 'POST', body: JSON.stringify(body) })
}

export function updateProduct(id: number, body: Partial<ProductPayload>): Promise<Product> {
  return apiFetch(`/api/v1/products/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
}

export function deleteProduct(id: number): Promise<void> {
  return apiFetch(`/api/v1/products/${id}`, { method: 'DELETE' })
}

/* ── 경비 ───────────────────────────────────────────── */

export interface ExpenseCategory {
  id: number
  name: string
  is_system: boolean
}

export interface Expense {
  id: number
  category_id: number
  category_name: string | null
  expense_date: string
  amount: string
  currency: string
  payee: string | null
  payment_method: string | null
  memo: string | null
  customer_id: number | null
  customer_name: string | null
  created_at: string
}

export interface ExpensePayload {
  category_id: number
  expense_date: string
  amount: string
  payee?: string | null
  payment_method?: string | null
  memo?: string | null
  customer_id?: number | null
}

export interface ExpenseFilter {
  page?: number; size?: number; from?: string; to?: string; category_id?: number; q?: string
}

function expenseQuery(f: ExpenseFilter): string {
  const p = new URLSearchParams()
  if (f.page) p.set('page', String(f.page))
  if (f.size) p.set('size', String(f.size))
  if (f.from) p.set('from', f.from)
  if (f.to) p.set('to', f.to)
  if (f.category_id) p.set('category_id', String(f.category_id))
  if (f.q) p.set('q', f.q)
  return p.toString()
}

export function listExpenseCategories(): Promise<ExpenseCategory[]> {
  return apiFetch('/api/v1/expense-categories')
}

export function listExpenses(f: ExpenseFilter = {}): Promise<Page<Expense>> {
  return apiFetch(`/api/v1/expenses?${expenseQuery(f)}`)
}

export function expenseSummary(f: ExpenseFilter = {}): Promise<{ total_amount: string; count: number }> {
  return apiFetch(`/api/v1/expenses/summary?${expenseQuery(f)}`)
}

export function createExpense(body: ExpensePayload): Promise<Expense> {
  return apiFetch('/api/v1/expenses', { method: 'POST', body: JSON.stringify(body) })
}

export function updateExpense(id: number, body: Partial<ExpensePayload>): Promise<Expense> {
  return apiFetch(`/api/v1/expenses/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
}

export function deleteExpense(id: number): Promise<void> {
  return apiFetch(`/api/v1/expenses/${id}`, { method: 'DELETE' })
}

/* ── 5C 스키마 확장 필드 반영 ─────────────────────────── */

// Customer에 relation 추가됨 — 아래 타입 확장으로 사용
export type CustomerRelation = 'customer' | 'supplier' | 'both' | null

/* ── 매출 ───────────────────────────────────────────── */

export interface SaleItem {
  id?: number
  product_id: number | null
  description: string | null
  qty: string
  unit_price: string
  amount?: string
}

export interface Sale {
  id: number
  customer_id: number
  customer_name: string | null
  doc_no: string
  issue_date: string | null
  due_date: string | null
  status: 'quote' | 'issued' | 'partially_paid' | 'paid' | 'cancelled'
  supply_amount: string
  tax_amount: string
  total_amount: string
  paid_amount: string
  receivable_amount: string
  shipped_at: string | null
  memo: string | null
  items: SaleItem[]
  created_at: string
}

export interface SaleCreatePayload {
  customer_id: number
  doc_no?: string | null
  issue_date?: string | null
  due_date?: string | null
  memo?: string | null
  items: { product_id: number | null; description?: string | null; qty: string; unit_price: string }[]
}

export function listSales(params: { page?: number; size?: number; status?: string; customer_id?: number } = {}): Promise<Page<Sale>> {
  const p = new URLSearchParams()
  if (params.page) p.set('page', String(params.page))
  if (params.size) p.set('size', String(params.size))
  if (params.status) p.set('status', params.status)
  if (params.customer_id) p.set('customer_id', String(params.customer_id))
  return apiFetch(`/api/v1/sales?${p}`)
}

export function getSale(id: number): Promise<Sale> {
  return apiFetch(`/api/v1/sales/${id}`)
}

export function createSale(body: SaleCreatePayload): Promise<Sale> {
  return apiFetch('/api/v1/sales', { method: 'POST', body: JSON.stringify(body) })
}

export function updateSale(id: number, body: Partial<SaleCreatePayload>): Promise<Sale> {
  return apiFetch(`/api/v1/sales/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
}

export function issueSale(id: number): Promise<Sale> {
  return apiFetch(`/api/v1/sales/${id}/issue`, { method: 'POST' })
}

export function cancelSale(id: number): Promise<Sale> {
  return apiFetch(`/api/v1/sales/${id}/cancel`, { method: 'POST' })
}

export function shipSale(id: number, idempotencyKey: string): Promise<Sale> {
  return apiFetch(`/api/v1/sales/${id}/ship`, {
    method: 'POST', headers: { 'Idempotency-Key': idempotencyKey },
  })
}

/* ── 수금·미수금 ─────────────────────────────────────── */

export interface Payment {
  id: number
  sale_id: number
  paid_date: string
  amount: string
  method: string | null
  memo: string | null
  created_at: string
}

export interface PaymentPayload {
  paid_date: string
  amount: string
  method?: string | null
  memo?: string | null
}

export function listPayments(saleId: number): Promise<Payment[]> {
  return apiFetch(`/api/v1/sales/${saleId}/payments`)
}

export function addPayment(saleId: number, body: PaymentPayload, idempotencyKey: string): Promise<Payment> {
  return apiFetch(`/api/v1/sales/${saleId}/payments`, {
    method: 'POST', body: JSON.stringify(body),
    headers: { 'Idempotency-Key': idempotencyKey },
  })
}

export interface ReceivableItem {
  sale_id: number
  doc_no: string
  customer_id: number
  customer_name: string | null
  total_amount: string
  paid_amount: string
  receivable_amount: string
  due_date: string | null
}

export interface ReceivableSummary {
  customer_id: number
  customer_name: string | null
  sale_count: number
  total_receivable: string
}

export function listReceivables(params: { page?: number; size?: number } = {}): Promise<Page<ReceivableItem>> {
  const p = new URLSearchParams()
  if (params.page) p.set('page', String(params.page))
  if (params.size) p.set('size', String(params.size))
  return apiFetch(`/api/v1/sales/receivables?${p}`)
}

export function receivablesByCustomer(): Promise<ReceivableSummary[]> {
  return apiFetch('/api/v1/sales/receivables/by-customer')
}

export interface SaleHistoryItem {
  action: string
  summary: Record<string, unknown> | null
  user_id: number | null
  created_at: string
}

export function saleHistory(id: number): Promise<SaleHistoryItem[]> {
  return apiFetch(`/api/v1/sales/${id}/history`)
}

/* ── 매입·발주 ───────────────────────────────────────── */

export interface PurchaseItem {
  id?: number
  product_id: number | null
  description: string | null
  qty: string
  unit_price: string
  amount?: string
  received_qty?: string
  remaining_qty?: string
}

export interface PurchaseFull {
  id: number
  customer_id: number
  supplier_name: string | null
  doc_no: string
  order_date: string | null
  expected_date: string | null
  status: 'draft' | 'ordered' | 'partially_received' | 'received' | 'cancelled'
  supply_amount: string
  tax_amount: string
  total_amount: string
  memo: string | null
  items: PurchaseItem[]
  created_at: string
}

export interface PurchaseCreatePayload {
  customer_id: number
  order_date?: string | null
  expected_date?: string | null
  memo?: string | null
  items: { product_id: number | null; description?: string | null; qty: string; unit_price: string }[]
}

export function listPurchasesFull(params: { page?: number; size?: number; status?: string; customer_id?: number } = {}): Promise<Page<PurchaseFull>> {
  const p = new URLSearchParams()
  if (params.page) p.set('page', String(params.page))
  if (params.size) p.set('size', String(params.size))
  if (params.status) p.set('status', params.status)
  if (params.customer_id) p.set('customer_id', String(params.customer_id))
  return apiFetch(`/api/v1/purchases?${p}`)
}

export function getPurchase(id: number): Promise<PurchaseFull> {
  return apiFetch(`/api/v1/purchases/${id}`)
}

export function createPurchase(body: PurchaseCreatePayload): Promise<PurchaseFull> {
  return apiFetch('/api/v1/purchases', { method: 'POST', body: JSON.stringify(body) })
}

export function updatePurchase(id: number, body: Partial<PurchaseCreatePayload>): Promise<PurchaseFull> {
  return apiFetch(`/api/v1/purchases/${id}`, { method: 'PATCH', body: JSON.stringify(body) })
}

export function confirmPurchase(id: number): Promise<PurchaseFull> {
  return apiFetch(`/api/v1/purchases/${id}/confirm`, { method: 'POST' })
}

export function cancelPurchase(id: number): Promise<PurchaseFull> {
  return apiFetch(`/api/v1/purchases/${id}/cancel`, { method: 'POST' })
}

export interface Receipt {
  id: number
  purchase_id: number
  received_date: string
  items: { purchase_item_id: number; qty: string }[]
  memo: string | null
  created_at: string
}

export function listReceipts(purchaseId: number): Promise<Receipt[]> {
  return apiFetch(`/api/v1/purchases/${purchaseId}/receipts`)
}

export function receivePurchase(
  purchaseId: number,
  body: { received_date: string; items: { purchase_item_id: number; qty: string }[]; memo?: string | null },
  idempotencyKey: string,
): Promise<Receipt> {
  return apiFetch(`/api/v1/purchases/${purchaseId}/receipts`, {
    method: 'POST', body: JSON.stringify(body),
    headers: { 'Idempotency-Key': idempotencyKey },
  })
}

/* ── 재고 ───────────────────────────────────────────── */

export interface Movement {
  id: number
  product_id: number
  sku: string | null
  product_name: string | null
  movement_type: 'in' | 'out' | 'adjust'
  qty: string
  ref_type: string | null
  ref_id: number | null
  moved_at: string
  by_user_id: number | null
}

export function listMovements(params: { page?: number; size?: number; product_id?: number } = {}): Promise<Page<Movement>> {
  const p = new URLSearchParams()
  if (params.page) p.set('page', String(params.page))
  if (params.size) p.set('size', String(params.size))
  if (params.product_id) p.set('product_id', String(params.product_id))
  return apiFetch(`/api/v1/inventory/movements?${p}`)
}

export function adjustStock(
  body: { product_id: number; qty: string; reason: string; location?: string },
  idempotencyKey: string,
): Promise<Movement> {
  return apiFetch('/api/v1/inventory/adjustments', {
    method: 'POST', body: JSON.stringify(body),
    headers: { 'Idempotency-Key': idempotencyKey },
  })
}
