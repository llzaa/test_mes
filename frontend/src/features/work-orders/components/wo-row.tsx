import { TableCell, TableRow } from '@/components/ui/table'
import type { WorkOrderOut } from '@/lib/api/generated/types.ts/workOrderOut'
import { formatDate, formatDateOnly } from '@/lib/format'
import { Link } from '@tanstack/react-router'
import { WoStatusBadge } from './wo-status-badge'
import { WoTypePill } from './wo-type-pill'

interface WoRowProps {
  wo: WorkOrderOut
}

/**
 * Single WO list row — pure presentational.
 *
 * Each cell wraps its content in a `<Link>` so the whole row acts as one
 * navigation target. View transitions are inherited from the router config
 * (`defaultViewTransition: true` in main.tsx — T5.1).
 *
 * T5.1 note: previously used plain `<a href>` due to vitest-browser-react
 * missing RouterContext (useContext(routerContext) returned null). Restored
 * to `<Link>` here; tests now use renderWithRouter() from
 * `@/test/router-stub` to satisfy the context requirement.
 *
 * Columns mirror the design bundle WorkOrdersList.
 */
export function WoRow({ wo }: WoRowProps) {
  return (
    <TableRow
      data-wo-row-id={wo.id}
      data-wo-row-status={wo.status}
      className="cursor-pointer hover:bg-secondary/50"
    >
      <TableCell className="p-0 font-mono text-xs font-semibold tabular-nums tracking-tight text-accent">
        <Link
          to="/projects/$projectId/work-orders/$workOrderId/"
          params={{ projectId: wo.project_id, workOrderId: wo.id }}
          className="block px-3.5 py-3"
        >
          {wo.number}
        </Link>
      </TableCell>
      <TableCell className="p-0">
        <Link
          to="/projects/$projectId/work-orders/$workOrderId/"
          params={{ projectId: wo.project_id, workOrderId: wo.id }}
          className="block px-3.5 py-3"
        >
          <WoTypePill type={wo.work_order_type} />
        </Link>
      </TableCell>
      <TableCell className="p-0 text-muted-foreground">
        <Link
          to="/projects/$projectId/work-orders/$workOrderId/"
          params={{ projectId: wo.project_id, workOrderId: wo.id }}
          className="block px-3.5 py-3"
        >
          {formatDateOnly(new Date(wo.work_date))}
        </Link>
      </TableCell>
      <TableCell className="p-0">
        <Link
          to="/projects/$projectId/work-orders/$workOrderId/"
          params={{ projectId: wo.project_id, workOrderId: wo.id }}
          className="block px-3.5 py-3"
        >
          <WoStatusBadge status={wo.status} />
        </Link>
      </TableCell>
      <TableCell className="p-0 text-muted-foreground">
        <Link
          to="/projects/$projectId/work-orders/$workOrderId/"
          params={{ projectId: wo.project_id, workOrderId: wo.id }}
          className="block px-3.5 py-3"
        >
          {wo.posted_at ? formatDate(new Date(wo.posted_at)) : '—'}
        </Link>
      </TableCell>
    </TableRow>
  )
}
