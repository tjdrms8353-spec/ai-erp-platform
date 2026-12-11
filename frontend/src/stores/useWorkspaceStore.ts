import { create } from 'zustand'
import { persist } from 'zustand/middleware'

/** 현재 활성 워크스페이스 — 전환 UX의 기준 상태. localStorage에 유지한다. */
interface WorkspaceState {
  currentWorkspaceId: number | null
  setCurrentWorkspace: (id: number | null) => void
}

export const useWorkspaceStore = create<WorkspaceState>()(
  persist(
    (set) => ({
      currentWorkspaceId: null,
      setCurrentWorkspace: (id) => set({ currentWorkspaceId: id }),
    }),
    { name: 'ai-erp-workspace' },
  ),
)
