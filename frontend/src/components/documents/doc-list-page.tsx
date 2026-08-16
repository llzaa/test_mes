import { Button } from '@/components/ui/button'
import { EmptyState } from '@/components/ui/empty-state'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { Link } from '@tanstack/react-router'
import type { ComponentProps } from 'react'

type LinkComponentProps = ComponentProps<typeof Link>

/**
 * Simplified navigation target descriptor that consumers return from
 * `rowTo` / `createTo` factories. Spread onto a `<Link>` — TanStack
 * Router accepts string `to` + object `params` + object `search`.
 */
export type DocLinkTarget = {
  to: string
  params?: Record<string, string | number>
  search?: Record<string, unknown>
}
import { Plus, Search } from 'lucide-react'
import { type ReactNode, useMemo, useState } from 'react'
import { DocFilterBar } from './doc-filter-bar'
import type { DocStatus } from './doc-status-badge'
import { ProjectFilter, type ProjectOption } from './project-filter'
import { StatusFilterPills, type StatusFilterValue } from './status-filter-pills'

export interface DocColumn<TRow> {
  key: string
  label: string
  render: (row: TRow) => ReactNode
  align?: 'left' | 'right' | 'center'
  /** Tailwind classes for the cell wrapper (e.g. mono-accent for ID column). */
  cellClassName?: string
}

interface DocListPageProps<TRow extends { id: number | string; status: DocStatus }> {
  title: string
  createLabel: string
  /**
   * Створення документа. **Мокап-варіант**: `onCreate` callback що виконує
   * мутацію `POST /api/{doc}/drafts/` та навігує на editor. `createTo`
   * залишається для backward compat (link-only).
   */
  onCreate?: () => void
  createTo?: DocLinkTarget
  /** Disable the create button (e.g. mutation in-flight). */
  createDisabled?: boolean
  rows: readonly TRow[]
  columns: readonly DocColumn<TRow>[]
  /** Project options for the optional project filter. Omit to hide the filter. */
  projects?: readonly ProjectOption[]
  /** Read row's project id for filtering. Required when `projects` is provided. */
  rowProjectId?: (row: TRow) => number | null
  /** TanStack Router target factory for the id-column link. */
  rowTo: (row: TRow) => DocLinkTarget
  emptyTitle?: string
  emptyBody?: string
}

/**
 * Shared shell for document list pages (MIN / GR / PR / SR).
 *
 * Renders the canonical layout:
 *   - h1 title + create button row
 *   - filter bar (project picker + status pills)
 *   - card with table OR empty-state
 *
 * Row clicks navigate via TanStack Router `useNavigate`. The id column
 * render fn typically also wraps in `<Link>` for keyboard nav / right-click
 * "open in new tab" — see GoodsReceipts list for a canonical example.
 *
 * Status filter never includes `cancelled` — documents are reversed via
 * `unpost`, not terminally cancelled (AGENTS.md rule 11).
 *
 * Mirrors mockup `DocListPage`
 * (`MES Design System/ui_kits/mes-app/components/DocCommon.jsx:535`).
 */
export function DocListPage<TRow extends { id: number | string; status: DocStatus }>({
  title,
  createLabel,
  onCreate,
  createTo,
  createDisabled,
  rows,
  columns,
  projects,
  rowProjectId,
  rowTo,
  emptyTitle = messages.documents.common.emptyTitle,
  emptyBody = messages.documents.common.emptyBody,
}: DocListPageProps<TRow>) {
  const [projectId, setProjectId] = useState<number | null>(null)
  const [statusF, setStatusF] = useState<StatusFilterValue>('all')

  const filtered = useMemo(() => {
    return rows.filter((r) => {
      if (statusF !== 'all' && r.status !== statusF) return false
      if (projectId != null && rowProjectId) {
        const pid = rowProjectId(r)
        if (pid !== projectId) return false
      }
      return true
    })
  }, [rows, statusF, projectId, rowProjectId])

  return (
    <div className="mx-auto max-w-[1280px] p-6" data-slot="doc-list-page">
      <div className="mb-4 flex items-start justify-between gap-4">
        <h1 className="m-0 text-[24px] font-bold leading-tight tracking-tight text-text-primary">
          {title}
        </h1>
        {onCreate ? (
          <Button
            type="button"
            data-slot="doc-create-btn"
            onClick={onCreate}
            disabled={createDisabled}
          >
            <Plus aria-hidden className="size-3.5" /> {createLabel}
          </Button>
        ) : createTo ? (
          <Button asChild data-slot="doc-create-btn">
            <Link {...(createTo as unknown as LinkComponentProps)}>
              <Plus aria-hidden className="size-3.5" /> {createLabel}
            </Link>
          </Button>
        ) : null}
      </div>

      <DocFilterBar>
        {projects && rowProjectId && (
          <ProjectFilter value={projectId} onChange={setProjectId} projects={projects} />
        )}
        <StatusFilterPills value={statusF} onChange={setStatusF} />
      </DocFilterBar>

      <div className="overflow-hidden rounded-lg border border-border bg-bg-card">
        {filtered.length === 0 ? (
          <EmptyState icon={Search} title={emptyTitle} body={emptyBody} />
        ) : (
          <table className="w-full border-separate border-spacing-0 text-sm">
            <thead>
              <tr>
                {columns.map((c) => (
                  <th
                    key={c.key}
                    scope="col"
                    className={cn(
                      'border-b border-border-light bg-secondary px-4 py-3 text-sm font-medium text-text-secondary',
                      c.align === 'right' && 'text-right',
                      c.align === 'center' && 'text-center',
                      !c.align && 'text-left',
                    )}
                  >
                    {c.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {filtered.map((r) => (
                <tr
                  key={r.id}
                  className="transition-colors hover:bg-bg-row-hover"
                  data-slot="doc-list-row"
                >
                  {columns.map((c, ci) => (
                    <td
                      key={c.key}
                      className={cn(
                        'border-t border-border px-4 py-3 align-middle text-sm text-text-primary',
                        c.align === 'right' && 'text-right',
                        c.align === 'center' && 'text-center',
                        c.cellClassName,
                      )}
                    >
                      {ci === 0 ? (
                        <Link
                          {...(rowTo(r) as unknown as LinkComponentProps)}
                          className="block w-full underline-offset-2 hover:underline focus-visible:underline"
                        >
                          {c.render(r)}
                        </Link>
                      ) : (
                        c.render(r)
                      )}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
