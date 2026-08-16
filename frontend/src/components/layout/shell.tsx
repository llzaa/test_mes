import type { ReactNode } from 'react'
import { Sidebar } from './sidebar'
import { Topbar } from './topbar'

interface ShellProps {
  children: ReactNode
  activeProjectId?: number
}

export function Shell({ children, activeProjectId }: ShellProps) {
  return (
    <div className="flex h-screen overflow-hidden">
      <Sidebar activeProjectId={activeProjectId} />
      <div className="flex flex-1 flex-col overflow-hidden">
        <Topbar />
        <main className="flex-1 overflow-auto p-6">{children}</main>
      </div>
    </div>
  )
}
