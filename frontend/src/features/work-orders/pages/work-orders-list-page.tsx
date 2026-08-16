import { projectQuery } from '@/features/projects/queries/projects-query'
import { messages } from '@/lib/i18n/messages'
import { Route } from '@/routes/projects/$projectId/_layout/work-orders/index'
import { useSuspenseQuery } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { FilterBar } from '../components/filter-bar'
import { WoCreatePopover } from '../components/wo-create-popover'
import { WoListTable } from '../components/wo-list-table'
import { workOrdersListQuery } from '../queries/work-orders-list-query'
import type { WoStatus } from '../types'

const PAGE_SIZE = 50

/**
 * Work orders list page (T3.13–T3.15 + T4.1-T4.3) — paginated, filterable.
 *
 * Layout follows the MES handoff WorkOrdersList screen — content capped at
 * 1280 px, header carries a project-coded eyebrow + counter + actions, and
 * the table card uses the dialog-radius (`rounded-lg`) so it reads as the
 * primary surface on the page.
 *
 * Filter param mapping:
 *  - URL search: `type`, `status` (short keys)
 *  - API params: `work_order_type`, `status` (snake_case, per spec §4.6)
 *
 * W4-B7: the page header now hosts a `WoCreatePopover` whose `onCreated`
 * navigates to the new draft's detail route (router context is required
 * here, but only at the page boundary — the popover itself stays
 * router-free, see use-create-wo.ts rationale).
 */
export function WorkOrdersListPage() {
  const { projectId } = Route.useParams()
  const search = Route.useSearch()
  const navigate = Route.useNavigate()
  const rootNavigate = useNavigate()

  const offset = (search.page - 1) * PAGE_SIZE
  const { data: page } = useSuspenseQuery(
    workOrdersListQuery({
      project_id: projectId,
      status: search.status,
      limit: PAGE_SIZE,
      offset,
    }),
  )
  const { data: project } = useSuspenseQuery(projectQuery(projectId))

  const onFilterChange = (next: { status?: WoStatus }) => {
    navigate({ search: () => ({ ...next, page: 1 }) })
  }

  const onPageChange = (next: number) => {
    navigate({ search: (prev) => ({ ...prev, page: next }) })
  }

  return (
    <div className="mx-auto max-w-[1280px]">
      <header className="mb-4 flex items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-extrabold leading-[1.5] tracking-tight">
            {messages.nav.workOrders}
          </h1>
          <p className="mt-1 text-xs text-muted-foreground">
            <span className="font-mono font-semibold uppercase tracking-wider text-accent">
              {project.code}
            </span>{' '}
            {project.name} ·{' '}
            <span className="font-mono tabular-nums font-semibold text-foreground">
              {page.items.length}
            </span>{' '}
            з <span className="font-mono tabular-nums text-foreground">{page.total}</span>{' '}
            {messages.workOrders.counterUnit}
          </p>
        </div>
        <WoCreatePopover
          projectId={projectId}
          onCreated={(wo) =>
            // `Route.useNavigate()` is narrowed to the list route's search
            // params; the global `useNavigate()` honours the typed route tree.
            rootNavigate({
              to: '/projects/$projectId/work-orders/$workOrderId/',
              params: { projectId, workOrderId: wo.id },
            })
          }
        />
      </header>
      <FilterBar status={search.status} onChange={onFilterChange} />
      <WoListTable
        workOrders={page.items}
        total={page.total}
        page={search.page}
        pageSize={PAGE_SIZE}
        onPageChange={onPageChange}
      />
    </div>
  )
}
