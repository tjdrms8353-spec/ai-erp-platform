/** 워크스페이스 유형별 메뉴 정의 — 모듈 활성·역할 기반 필터링. */
import type { Role, WorkspaceType } from '@/api/workspaces'

export interface MenuItem {
  path: string
  label: string
  /** 필요 모듈 — undefined면 항상 표시 */
  module?: string
  /** 쓰기 권한 필요 메뉴 여부(표시는 모두, 이 필드는 미래 확장용) */
  minRole?: Role
  /** 아직 미구현 — "준비 중" 표시 */
  upcoming?: boolean
}

const ROLE_ORDER: Role[] = ['viewer', 'member', 'admin', 'owner']

export function roleAtLeast(role: Role, min: Role): boolean {
  return ROLE_ORDER.indexOf(role) >= ROLE_ORDER.indexOf(min)
}

export const TYPE_LABELS: Record<WorkspaceType, string> = {
  PERSONAL: '개인',
  SOLE_PROPRIETOR: '개인사업자',
  COMPANY: '기업',
}

export const ROLE_LABELS: Record<Role, string> = {
  owner: '소유자', admin: '관리자', member: '멤버', viewer: '조회 전용',
}

const PERSONAL_MENU: MenuItem[] = [
  { path: '/app', label: '홈' },
  { path: '/app/accounts', label: '계좌 관리', module: 'accounts' },
  { path: '/app/transactions', label: '수입·지출 관리', module: 'transactions' },
  { path: '/app/categories', label: '카테고리 관리', module: 'transactions' },
  { path: '/app/analytics', label: '소비 분석', module: 'transactions' },
  { path: '/app/schedules', label: '일정 관리', module: 'schedules' },
  { path: '/app/todos', label: '할 일 관리', module: 'todos' },
  { path: '/app/documents', label: '개인 문서함', module: 'documents' },
  { path: '/app/ai-documents', label: 'AI 문서 분석' },
  { path: '/app/ai-assistant', label: 'AI 업무 비서', module: 'ai_assistant' },
  { path: '/app/settings', label: '설정' },
]

const BUSINESS_MENU: MenuItem[] = [
  { path: '/app', label: '홈' },
  { path: '/app/customers', label: '거래처 관리', module: 'customers' },
  { path: '/app/products', label: '상품 관리', module: 'products' },
  { path: '/app/sales', label: '매출 관리', module: 'sales' },
  { path: '/app/receivables', label: '수금·미수금 관리', module: 'sales' },
  { path: '/app/purchases', label: '매입·발주 관리', module: 'purchases' },
  { path: '/app/inventory', label: '재고 관리', module: 'inventory' },
  { path: '/app/expenses', label: '경비 관리', module: 'expenses' },
  { path: '/app/ai-documents', label: 'AI 문서 분석' },
  { path: '/app/ai-assistant', label: 'AI 업무 비서', module: 'ai_assistant' },
  { path: '/app/settings', label: '설정' },
]

export function menusForType(type: WorkspaceType): MenuItem[] {
  return type === 'PERSONAL' ? PERSONAL_MENU : BUSINESS_MENU
}

/** 활성 모듈 기준 표시 가능 메뉴 — 모듈 없는 메뉴(홈·설정)는 항상 표시. */
export function visibleMenus(items: MenuItem[], enabledModules: string[]): MenuItem[] {
  return items.filter((m) => !m.module || enabledModules.includes(m.module))
}
