import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { lazy, Suspense } from 'react'
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom'
import { AppLayout } from '@/components/AppLayout'
import { ModuleGuard } from '@/components/ModuleGuard'
import { AuthPage } from '@/pages/AuthPage'
// 라우트 단위 코드 분할 — 초기 로딩에 불필요한 업무 페이지는 해당 경로 진입 시에만 로드한다.
// AuthPage·HomePage만 정적 유지(초기 진입 경로).
import { HomePage } from '@/pages/HomePage'
import { LandingPage } from '@/pages/LandingPage'
import { PlaceholderPage } from '@/pages/PlaceholderPage'

const CustomersPage = lazy(() => import('@/pages/CustomersPage'))
const ExpensesPage = lazy(() => import('@/pages/ExpensesPage'))
const HealthCheckPage = lazy(() => import('@/pages/HealthCheckPage').then((m) => ({ default: m.HealthCheckPage })))
const InviteAcceptPage = lazy(() => import('@/pages/InviteAcceptPage').then((m) => ({ default: m.InviteAcceptPage })))
const ProductsPage = lazy(() => import('@/pages/ProductsPage'))
const PurchasesPage = lazy(() => import('@/pages/PurchasesPage'))
const InventoryPage = lazy(() => import('@/pages/InventoryPage'))
const ReceivablesPage = lazy(() => import('@/pages/ReceivablesPage'))
const SalesPage = lazy(() => import('@/pages/SalesPage'))
const SettingsPage = lazy(() => import('@/pages/SettingsPage').then((m) => ({ default: m.SettingsPage })))
const WorkspacesPage = lazy(() => import('@/pages/WorkspacesPage').then((m) => ({ default: m.WorkspacesPage })))
const WorkspaceSettingsPage = lazy(() => import('@/pages/WorkspaceSettingsPage').then((m) => ({ default: m.WorkspaceSettingsPage })))
const AccountsPage = lazy(() => import('@/pages/personal/AccountsPage'))
const AnalyticsPage = lazy(() => import('@/pages/personal/AnalyticsPage'))
const CategoriesPage = lazy(() => import('@/pages/personal/CategoriesPage'))
const TransactionsPage = lazy(() => import('@/pages/personal/TransactionsPage'))
const SchedulesPage = lazy(() => import('@/pages/personal/SchedulesPage'))
const TodosPage = lazy(() => import('@/pages/personal/TodosPage'))
const DocumentsPage = lazy(() => import('@/pages/personal/DocumentsPage'))
const AiDocumentsPage = lazy(() => import('@/pages/AiDocumentsPage'))
const AiAssistantPage = lazy(() => import('@/pages/AiAssistantPage'))
const GuidePage = lazy(() => import('@/pages/GuidePage').then((m) => ({ default: m.GuidePage })))

/** 지연 로딩 fallback — 페이지 전환 중 짧은 로딩 표시 */
function LazyFallback() {
  return (
    <div className="flex items-center justify-center py-12 text-sm text-slate-400" role="status" aria-live="polite">
      화면을 불러오는 중입니다…
    </div>
  )
}

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, staleTime: 10_000 },
  },
})

/** /app 하위 업무 라우트 — path는 menus.ts의 메뉴와 1:1 대응. module 지정 시 비활성 모듈 접근 차단.
 * component 없는 라우트는 준비 중 페이지로 렌더링된다. */
const APP_ROUTES: { path: string; module?: string; component?: React.ComponentType }[] = [
  { path: 'accounts', module: 'accounts', component: AccountsPage },
  { path: 'transactions', module: 'transactions', component: TransactionsPage },
  { path: 'categories', module: 'transactions', component: CategoriesPage },
  { path: 'analytics', module: 'transactions', component: AnalyticsPage },
  { path: 'schedules', module: 'schedules', component: SchedulesPage },
  { path: 'todos', module: 'todos', component: TodosPage },
  { path: 'documents', module: 'documents', component: DocumentsPage },
  { path: 'customers', module: 'customers', component: CustomersPage },
  { path: 'products', module: 'products', component: ProductsPage },
  { path: 'sales', module: 'sales', component: SalesPage },
  { path: 'receivables', module: 'sales', component: ReceivablesPage },
  { path: 'purchases', module: 'purchases', component: PurchasesPage },
  { path: 'inventory', module: 'inventory', component: InventoryPage },
  { path: 'expenses', module: 'expenses', component: ExpensesPage },
  { path: 'ai-documents', component: AiDocumentsPage },
  { path: 'ai-assistant', module: 'ai_assistant', component: AiAssistantPage },
]

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Suspense fallback={<LazyFallback />}>
        <Routes>
          <Route path="/" element={<LandingPage />} />
          <Route path="/login" element={<AuthPage />} />
          <Route path="/guide" element={<GuidePage />} />
          <Route path="/health" element={<HealthCheckPage />} />
          <Route path="/workspaces" element={<WorkspacesPage />} />
          <Route path="/workspaces/:id" element={<WorkspaceSettingsPage />} />
          <Route path="/invite/:token" element={<InviteAcceptPage />} />

          {/* 인증 + 워크스페이스 필요 영역 */}
          <Route path="/app" element={<AppLayout />}>
            <Route index element={<HomePage />} />
            <Route path="settings" element={<SettingsPage />} />
            {APP_ROUTES.map((r) => (
              <Route
                key={r.path}
                path={r.path}
                element={
                  <ModuleGuard module={r.module}>
                    {r.component ? <r.component /> : <PlaceholderPage />}
                  </ModuleGuard>
                }
              />
            ))}
            <Route path="*" element={<Navigate to="/app" replace />} />
          </Route>
        </Routes>
        </Suspense>
      </BrowserRouter>
    </QueryClientProvider>
  )
}
