import { create } from 'zustand'
import { createJSONStorage, persist } from 'zustand/middleware'

interface UiState {
  sidebarCollapsed: boolean
  toggleSidebar: () => void
  setSidebarCollapsed: (collapsed: boolean) => void
  // Last project the user actively worked in (entered via `/projects/$id/...`).
  // URL stays the source of truth WHILE inside the project subtree; this value
  // is only read as a fallback on global routes, so the «Поточний проєкт»
  // sidebar context survives navigating out into a global folder instead of
  // vanishing. Persisted so it also survives a reload.
  lastActiveProjectId: number | null
  setLastActiveProjectId: (id: number | null) => void
}

export const useUiStore = create<UiState>()(
  persist(
    (set) => ({
      sidebarCollapsed: false,
      toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
      setSidebarCollapsed: (collapsed) => set({ sidebarCollapsed: collapsed }),
      lastActiveProjectId: null,
      setLastActiveProjectId: (id) => set({ lastActiveProjectId: id }),
    }),
    {
      name: 'mes-ui',
      storage: createJSONStorage(() => localStorage),
    },
  ),
)
