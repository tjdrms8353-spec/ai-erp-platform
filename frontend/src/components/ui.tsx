/** 공통 UI 컴포넌트 — 업무용 SaaS 디자인 시스템 (미니멀, 가독성 우선). */
import { ApiError } from '@/api/errors'
import { create } from 'zustand'
import { useEffect, useId, useRef } from 'react'
import type { ButtonHTMLAttributes, ReactNode, SelectHTMLAttributes, InputHTMLAttributes } from 'react'

// ── 버튼 ──────────────────────────────────────────────

type ButtonVariant = 'primary' | 'secondary' | 'danger' | 'ghost'

const btnCls: Record<ButtonVariant, string> = {
  primary: 'bg-blue-600 text-white hover:bg-blue-700 disabled:opacity-50',
  secondary: 'border border-slate-300 bg-white text-slate-700 hover:bg-slate-50 disabled:opacity-50',
  danger: 'bg-red-600 text-white hover:bg-red-700 disabled:opacity-50',
  ghost: 'text-slate-600 hover:bg-slate-100 disabled:opacity-50',
}

export function Button({
  variant = 'primary',
  className = '',
  ...props
}: ButtonHTMLAttributes<HTMLButtonElement> & { variant?: ButtonVariant }) {
  return (
    <button
      className={`rounded-lg px-4 py-2 text-sm font-medium transition-colors ${btnCls[variant]} ${className}`}
      {...props}
    />
  )
}

// ── 입력 ──────────────────────────────────────────────

export const inputCls =
  'w-full rounded-lg border border-slate-300 px-3 py-2 text-sm outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500 disabled:bg-slate-50'

export function Input(props: InputHTMLAttributes<HTMLInputElement>) {
  return <input className={`${inputCls} ${props.className ?? ''}`} {...props} />
}

export function Select({ children, ...props }: SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select className={`${inputCls} ${props.className ?? ''}`} {...props}>
      {children}
    </select>
  )
}

export function Field({ label, children, hint }: { label: string; hint?: string; children: ReactNode }) {
  return (
    <div>
      <label className="mb-1 block text-sm font-medium text-slate-700">{label}</label>
      {children}
      {hint && <p className="mt-1 text-xs text-slate-400">{hint}</p>}
    </div>
  )
}

// ── 카드 ──────────────────────────────────────────────

export function Card({ title, children, className = '', actions }: {
  title?: string; children: ReactNode; className?: string; actions?: ReactNode
}) {
  return (
    <div className={`rounded-xl border border-slate-200 bg-white p-5 shadow-sm ${className}`}>
      {(title || actions) && (
        <div className="mb-4 flex items-center justify-between">
          {title && <h3 className="text-sm font-semibold text-slate-800">{title}</h3>}
          {actions}
        </div>
      )}
      {children}
    </div>
  )
}

// ── 테이블 ────────────────────────────────────────────

export function DataTable<T>({
  columns, rows, empty, onRowClick,
}: {
  columns: { key: string; label: string; render?: (row: T) => ReactNode; className?: string }[]
  rows: T[]
  empty?: string
  onRowClick?: (row: T) => void
}) {
  if (rows.length === 0) return <EmptyState message={empty ?? '데이터가 없습니다'} />
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-slate-200 text-left text-xs font-medium text-slate-500">
            {columns.map((c) => <th key={c.key} className="px-3 py-2">{c.label}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr
              key={i}
              className={`border-b border-slate-100 ${onRowClick ? 'cursor-pointer hover:bg-slate-50' : ''}`}
              onClick={() => onRowClick?.(row)}
            >
              {columns.map((c) => (
                <td key={c.key} className={`px-3 py-2.5 text-slate-700 ${c.className ?? ''}`}>
                  {c.render ? c.render(row) : String((row as Record<string, unknown>)[c.key] ?? '')}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export function Pagination({ page, size, total, onPage }: {
  page: number; size: number; total: number; onPage: (p: number) => void
}) {
  const totalPages = Math.max(1, Math.ceil(total / size))
  if (totalPages <= 1) return null
  return (
    <div className="mt-4 flex items-center justify-center gap-2 text-sm">
      <Button variant="secondary" disabled={page <= 1} onClick={() => onPage(page - 1)}>이전</Button>
      <span className="text-slate-500">{page} / {totalPages}</span>
      <Button variant="secondary" disabled={page >= totalPages} onClick={() => onPage(page + 1)}>다음</Button>
    </div>
  )
}

// ── 상태 표시 ─────────────────────────────────────────

const statusCls: Record<string, string> = {
  // 공통
  pending: 'bg-amber-50 text-amber-700', processing: 'bg-blue-50 text-blue-700',
  completed: 'bg-emerald-50 text-emerald-700', partial: 'bg-amber-50 text-amber-700',
  failed: 'bg-red-50 text-red-700', review: 'bg-amber-50 text-amber-700',
  done: 'bg-emerald-50 text-emerald-700', cancelled: 'bg-slate-100 text-slate-500',
  active: 'bg-emerald-50 text-emerald-700', inactive: 'bg-slate-100 text-slate-500',
  validated: 'bg-emerald-50 text-emerald-700', needs_edit: 'bg-amber-50 text-amber-700',
  approved: 'bg-blue-50 text-blue-700', rejected: 'bg-red-50 text-red-700',
  registering: 'bg-blue-50 text-blue-700', registered: 'bg-emerald-50 text-emerald-700',
  register_failed: 'bg-red-50 text-red-700',
  // 매출
  quote: 'bg-slate-100 text-slate-600', issued: 'bg-blue-50 text-blue-700',
  partially_paid: 'bg-amber-50 text-amber-700', paid: 'bg-emerald-50 text-emerald-700',
  // 매입
  draft: 'bg-slate-100 text-slate-600', ordered: 'bg-blue-50 text-blue-700',
  partially_received: 'bg-amber-50 text-amber-700', received: 'bg-emerald-50 text-emerald-700',
}

const statusLabel: Record<string, string> = {
  pending: '대기 중', processing: '처리 중', completed: '완료', partial: '부분 완료',
  failed: '실패', review: '검토 필요', done: '완료', cancelled: '취소됨',
  active: '사용 가능', inactive: '사용 불가', validated: '검증 통과', needs_edit: '수정 필요',
  approved: '승인 완료', rejected: '반려', registering: '등록 처리 중',
  registered: '등록 완료', register_failed: '등록 실패',
  quote: '견적', issued: '확정', partially_paid: '부분입금', paid: '완납',
  draft: '작성 중', ordered: '발주됨', partially_received: '부분입고', received: '입고완료',
}

export function StatusBadge({ status }: { status: string }) {
  return (
    <span className={`inline-block rounded-full px-2 py-0.5 text-xs font-medium ${statusCls[status] ?? 'bg-slate-100 text-slate-600'}`}>
      {statusLabel[status] ?? status}
    </span>
  )
}

// ── 모달 ──────────────────────────────────────────────

const FOCUSABLE_SELECTOR = [
  'a[href]',
  'button:not([disabled])',
  'input:not([disabled])',
  'select:not([disabled])',
  'textarea:not([disabled])',
  '[tabindex]:not([tabindex="-1"])',
].join(',')

// 동시에 여러 모달이 열려 있을 때 가장 위 모달만 키보드 이벤트를 처리하기 위한 경량 스택.
const modalStack: string[] = []

function focusableElements(root: HTMLElement): HTMLElement[] {
  return Array.from(root.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR))
    .filter((el) => !el.hasAttribute('disabled') && el.getAttribute('aria-hidden') !== 'true')
}

export function Modal({ open, title, onClose, children }: {
  open: boolean; title: string; onClose: () => void; children: ReactNode
}) {
  if (!open) return null
  return <ModalContent title={title} onClose={onClose}>{children}</ModalContent>
}

function ModalContent({ title, onClose, children }: {
  title: string; onClose: () => void; children: ReactNode
}) {
  const titleId = useId()
  const panelRef = useRef<HTMLDivElement>(null)
  const restoreFocusRef = useRef<HTMLElement | null>(null)

  useEffect(() => {
    restoreFocusRef.current = document.activeElement instanceof HTMLElement ? document.activeElement : null
    modalStack.push(titleId)

    // 확인·삭제·실제 등록 버튼이 아니라 취소/입력 등 안전한 첫 요소로 초기 포커스를 둔다.
    const panel = panelRef.current
    const initial = panel
      ? focusableElements(panel).find((el) => el.dataset.modalClose !== 'true') ?? panel
      : null
    initial?.focus({ preventScroll: true })

    return () => {
      const idx = modalStack.indexOf(titleId)
      if (idx >= 0) modalStack.splice(idx, 1)
      const previous = restoreFocusRef.current
      if (previous?.isConnected) previous.focus({ preventScroll: true })
    }
  }, [titleId])

  useEffect(() => {
    const onKeyDown = (event: KeyboardEvent) => {
      if (modalStack[modalStack.length - 1] !== titleId) return

      if (event.key === 'Escape') {
        event.preventDefault()
        onClose()
        return
      }
      if (event.key !== 'Tab') return

      const panel = panelRef.current
      if (!panel) return
      const focusables = focusableElements(panel)
      if (focusables.length === 0) {
        event.preventDefault()
        panel.focus({ preventScroll: true })
        return
      }

      const first = focusables[0]
      const last = focusables[focusables.length - 1]
      const active = document.activeElement as HTMLElement | null
      if (event.shiftKey) {
        if (active === first || !panel.contains(active)) {
          event.preventDefault()
          last.focus({ preventScroll: true })
        }
      } else if (active === last || !panel.contains(active)) {
        event.preventDefault()
        first.focus({ preventScroll: true })
      }
    }

    document.addEventListener('keydown', onKeyDown, true)
    return () => document.removeEventListener('keydown', onKeyDown, true)
  }, [onClose, titleId])

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/40 p-4" onClick={onClose}>
      <div
        ref={panelRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        tabIndex={-1}
        className="max-h-[calc(100vh-2rem)] w-full max-w-lg overflow-y-auto rounded-xl bg-white p-6 shadow-xl outline-none"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="mb-4 flex items-center justify-between">
          <h2 id={titleId} className="text-lg font-semibold text-slate-800">{title}</h2>
          <button
            type="button"
            data-modal-close="true"
            aria-label="모달 닫기"
            className="text-slate-400 hover:text-slate-600"
            onClick={onClose}
          >
            ✕
          </button>
        </div>
        {children}
      </div>
    </div>
  )
}

export function ConfirmDialog({ open, title, message, confirmLabel = '확인', danger, confirmDisabled, onConfirm, onCancel }: {
  open: boolean; title: string; message: string; confirmLabel?: string
  danger?: boolean; confirmDisabled?: boolean; onConfirm: () => void; onCancel: () => void
}) {
  return (
    <Modal open={open} title={title} onClose={onCancel}>
      <p className="whitespace-pre-line text-sm text-slate-600">{message}</p>
      <div className="mt-6 flex justify-end gap-2">
        <Button variant="secondary" onClick={onCancel}>취소</Button>
        <Button variant={danger ? 'danger' : 'primary'} disabled={confirmDisabled} onClick={onConfirm}>{confirmLabel}</Button>
      </div>
    </Modal>
  )
}

// ── 토스트 ────────────────────────────────────────────

interface ToastItem { id: number; message: string; kind: 'success' | 'error' | 'info' }

interface ToastState {
  toasts: ToastItem[]
  push: (message: string, kind?: ToastItem['kind']) => void
  dismiss: (id: number) => void
}

let toastSeq = 0

export const useToastStore = create<ToastState>((set) => ({
  toasts: [],
  push: (message, kind = 'info') => {
    const id = ++toastSeq
    set((s) => ({ toasts: [...s.toasts, { id, message, kind }] }))
    setTimeout(() => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })), 4000)
  },
  dismiss: (id) => set((s) => ({ toasts: s.toasts.filter((t) => t.id !== id) })),
}))

export const toast = {
  success: (m: string) => useToastStore.getState().push(m, 'success'),
  error: (m: string) => useToastStore.getState().push(m, 'error'),
  info: (m: string) => useToastStore.getState().push(m, 'info'),
}

const toastCls = {
  success: 'border-emerald-200 bg-emerald-50 text-emerald-800',
  error: 'border-red-200 bg-red-50 text-red-800',
  info: 'border-blue-200 bg-blue-50 text-blue-800',
}

export function ToastHost() {
  const { toasts, dismiss } = useToastStore()
  return (
    <div className="fixed bottom-4 right-4 z-[60] flex w-80 flex-col gap-2">
      {toasts.map((t) => (
        <button
          key={t.id}
          className={`rounded-lg border p-3 text-left text-sm shadow-sm ${toastCls[t.kind]}`}
          onClick={() => dismiss(t.id)}
        >
          {t.message}
        </button>
      ))}
    </div>
  )
}

// ── 상태 화면 ─────────────────────────────────────────

export function Spinner() {
  return (
    <div className="flex items-center justify-center p-12">
      <div className="h-8 w-8 animate-spin rounded-full border-2 border-slate-200 border-t-blue-600" />
    </div>
  )
}

export function EmptyState({ message = '데이터가 없습니다', children }: { message?: string; children?: ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 p-10 text-center">
      <p className="text-sm text-slate-400">{message}</p>
      {children}
    </div>
  )
}

export function ErrorState({ message = '오류가 발생했습니다', error, onRetry }: {
  message?: string; error?: unknown; onRetry?: () => void
}) {
  const msg = error instanceof ApiError ? error.message : error instanceof Error ? error.message : message
  return (
    <div className="flex flex-col items-center justify-center gap-3 p-10 text-center">
      <p className="text-sm text-red-600">{msg}</p>
      {onRetry && <Button variant="secondary" onClick={onRetry}>다시 시도</Button>}
    </div>
  )
}

export function ForbiddenState({ message = '이 화면에 접근할 권한이 없습니다' }: { message?: string }) {
  return (
    <div className="flex flex-col items-center justify-center gap-3 p-16 text-center">
      <p className="text-4xl">🔒</p>
      <h2 className="text-lg font-semibold text-slate-800">접근 권한 없음</h2>
      <p className="text-sm text-slate-500">{message}</p>
    </div>
  )
}

export function PageHeader({ title, description, actions }: {
  title: string; description?: string; actions?: ReactNode
}) {
  return (
    <div className="mb-6 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-xl font-bold text-slate-900">{title}</h1>
        {description && <p className="mt-1 text-sm text-slate-500">{description}</p>}
      </div>
      {actions && <div className="flex gap-2">{actions}</div>}
    </div>
  )
}
