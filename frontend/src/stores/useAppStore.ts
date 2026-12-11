import { create } from 'zustand'

/** 전역 UI 상태 (인증/워크스페이스 상태는 2단계-3 이후 추가). */
interface AppState {
  sidebarOpen: boolean
  toggleSidebar: () => void
}

export const useAppStore = create<AppState>((set) => ({
  sidebarOpen: true,
  toggleSidebar: () => set((s) => ({ sidebarOpen: !s.sidebarOpen })),
}))
