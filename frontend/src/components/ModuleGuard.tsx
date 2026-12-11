/** 모듈 접근 가드 — 비활성 모듈·직접 URL 접근 차단 (프론트 편의, 실제 보안은 백엔드). */
import { useQuery } from '@tanstack/react-query'
import type { ReactNode } from 'react'

import { listModules } from '@/api/workspaces'
import { useAuthStore } from '@/stores/useAuthStore'
import { useWorkspaceStore } from '@/stores/useWorkspaceStore'
import { ForbiddenState, Spinner } from './ui'

/** 필요 모듈이 비활성이면 403 화면을 보여준다. module 없으면 항상 통과. */
export function ModuleGuard({ module, children }: { module?: string; children: ReactNode }) {
  const { accessToken } = useAuthStore()
  const { currentWorkspaceId } = useWorkspaceStore()
  const { data: modules, isLoading } = useQuery({
    queryKey: ['workspaces', currentWorkspaceId, 'modules'],
    queryFn: () => listModules(accessToken!, currentWorkspaceId!),
    enabled: !!module && !!currentWorkspaceId,
  })

  if (!module) return <>{children}</>
  if (isLoading || !modules) return <Spinner />
  const enabled = modules.find((m) => m.module_code === module)?.enabled
  if (!enabled) return <ForbiddenState message="비활성화된 모듈입니다. 워크스페이스 설정에서 모듈을 활성화해주세요." />
  return <>{children}</>
}
