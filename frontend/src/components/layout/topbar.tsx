import { Breadcrumbs } from './breadcrumbs'

export function Topbar() {
  // Theme toggle moved into the sidebar footer (Shell.jsx §5.5a.3).
  // Header keeps just the breadcrumbs trail.
  return (
    <header className="flex h-12 items-center border-b border-border bg-background px-4">
      <Breadcrumbs />
    </header>
  )
}
