import { create } from 'zustand'
import type { Run } from './api'

interface WorkspaceState {
  activeRun: Run | null
  setActiveRun: (run: Run | null) => void
}

export const useWorkspace = create<WorkspaceState>((set) => ({
  activeRun: null,
  setActiveRun: (activeRun) => set({ activeRun }),
}))
