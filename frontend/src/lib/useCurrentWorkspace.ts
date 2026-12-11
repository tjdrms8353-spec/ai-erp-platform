/** 현재 워크스페이스 조회 훅 — 최신 API 목록 우선, 로그인 스냅샷(user.workspaces)은 폴백.
 * 새로 생성/초대 수락한 워크스페이스는 user.workspaces에 없을 수 있으므로 반드시 이 훅을 사용한다.
 * AppLayout과 같은 쿼리 키를 써 캐시를 공유한다.
 */
import { useQuery } from '@tanstack/react-query'

import { listWorkspaces } from '@/api/workspaces'
import { useAuthStore } from '@/stores/useAuthStore'
import { useWorkspaceStore } from '@/stores/useWorkspaceStore'

export function useCurrentWorkspace() {
  const { accessToken, user } = useAuthStore()
  const { currentWorkspaceId } = useWorkspaceStore()

  const { data: workspaces } = useQuery({
    queryKey: ['workspaces', 'list', user?.id],
    queryFn: () => listWorkspaces(accessToken!),
    enabled: !!accessToken && !!user,
  })

  const current =
    workspaces?.find((w) => w.id === currentWorkspaceId) ??
    user?.workspaces.find((w) => w.id === currentWorkspaceId) ??
    null

  return { current, workspaces, currentWorkspaceId }
}
