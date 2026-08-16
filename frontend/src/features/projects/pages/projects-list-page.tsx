import { Shell } from '@/components/layout/shell'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { useIsAdmin } from '@/features/auth/hooks/use-is-admin'
import type { ProjectSchema } from '@/lib/api/generated/types.ts/projectSchema'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { FileJson, Plus, Search } from 'lucide-react'
import { useMemo, useState } from 'react'
import { ProjectCreateDialog } from '../components/project-create-dialog'
import { ProjectDeleteDialog } from '../components/project-delete-dialog'
import { ProjectEditDialog } from '../components/project-edit-dialog'
import { ProjectsTable } from '../components/projects-table'
import { projectsListQuery } from '../queries/projects-query'

/**
 * Projects list page — tables-first per redesign brief §4.
 *
 * Header shape mirrors the handoff `screens/ProjectsList.jsx`: bare h1
 * (inherits the @layer base size 26.25 px / weight 800) with a counter
 * subtitle "X проєктів · Y активних". The "Новий проєкт" CTA + per-row
 * edit/delete dropdown are admin-only (`useIsAdmin()`).
 *
 * Toolbar: search filters code / name / customer client-side. The card-view
 * toggle that used to live here was dropped — the table is the canonical
 * representation; cards offered no extra information.
 */
export function ProjectsListPage() {
  const { data: projects } = useSuspenseQuery(projectsListQuery())
  const [filter, setFilter] = useState('')
  const [createOpen, setCreateOpen] = useState(false)
  const [editTarget, setEditTarget] = useState<ProjectSchema | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<ProjectSchema | null>(null)
  const isAdmin = useIsAdmin()
  const activeCount = projects.filter((p) => p.is_active).length

  const filtered = useMemo(() => {
    const q = filter.trim().toLowerCase()
    if (!q) return projects
    return projects.filter(
      (p) =>
        p.code.toLowerCase().includes(q) ||
        p.name.toLowerCase().includes(q) ||
        p.customer_name.toLowerCase().includes(q),
    )
  }, [projects, filter])

  const emptyMessage = filter ? messages.projects.emptySearch : undefined

  return (
    <Shell>
      {/* Handoff caps every list/dashboard screen at 1280 px content width
          (`screens/ProjectsList.jsx`, `Inventory.jsx`, `BomTree.jsx`,
          `TransactionsLog.jsx`, `DeficitsTree.jsx`, `ProjectDashboard.jsx`).
          Promote to Shell when the second list page asks for it. */}
      <div className="mx-auto max-w-[1280px]">
        <header className="mb-6 flex items-start justify-between gap-4">
          <div>
            {/* Match handoff h1 line-height (1.5) — same root cause as login:
              @layer base h1 forces leading-tight (1.15), losing 7 px of
              vertical air around the title. */}
            <h1 className="text-2xl font-extrabold tracking-tight leading-[1.5]">
              {messages.nav.projects}
            </h1>
            <div className="mt-1 text-sm text-muted-foreground">
              {messages.projects.counter.total(projects.length)} ·{' '}
              {messages.projects.counter.active(activeCount)}
            </div>
          </div>
          {isAdmin && (
            <div className="flex items-center gap-2">
              <Button variant="outline" asChild>
                <Link to="/projects/import/">
                  <FileJson size={14} />
                  {messages.projects.buttons.import}
                </Link>
              </Button>
              <Button onClick={() => setCreateOpen(true)}>
                <Plus size={14} />
                {messages.projects.buttons.new}
              </Button>
            </div>
          )}
        </header>

        <div className="mb-3.5 flex items-center gap-3">
          {/* 406 px = 360 declared + 22+22 padding (handoff Input is content-box,
            ours is border-box). Pin total width to match handoff visual. */}
          <div className="relative max-w-[406px] flex-1">
            <Search
              size={14}
              className="absolute left-3 top-1/2 -translate-y-1/2 text-muted-foreground"
              aria-hidden="true"
            />
            <Input
              type="search"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
              placeholder={messages.projects.searchPlaceholder}
              className="pl-9"
              aria-label={messages.common.search}
            />
          </div>
        </div>

        <ProjectsTable
          projects={filtered}
          emptyMessage={emptyMessage}
          onEdit={isAdmin ? setEditTarget : undefined}
          onDelete={isAdmin ? setDeleteTarget : undefined}
        />
      </div>

      <ProjectCreateDialog open={createOpen} onOpenChange={setCreateOpen} />
      <ProjectEditDialog
        open={editTarget !== null}
        project={editTarget}
        onOpenChange={(next) => {
          if (!next) setEditTarget(null)
        }}
      />
      <ProjectDeleteDialog
        open={deleteTarget !== null}
        project={deleteTarget}
        onOpenChange={(next) => {
          if (!next) setDeleteTarget(null)
        }}
      />
    </Shell>
  )
}
