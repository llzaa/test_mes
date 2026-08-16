import { EmptyState } from '@/components/ui/empty-state'
import { Table, TableBody, TableHead, TableHeader, TableRow } from '@/components/ui/table'
import { InlinePagination } from '@/features/work-orders/components/inline-pagination'
import type { WorkOrderOut } from '@/lib/api/generated/types.ts/workOrderOut'
import { messages } from '@/lib/i18n/messages'
import { Wrench } from 'lucide-react'
import { WoRow } from './wo-row'

interface WoListTableProps {
  workOrders: readonly WorkOrderOut[]
  total: number
  page: number
  pageSize: number
  onPageChange: (next: number) => void
}

/**
 * Work-orders list table (UI-only).
 *
 * Decoupled from URL state so it can be unit-tested without a router
 * context — the `<WorkOrdersListPage>` wrapper bridges TanStack Router
 * search params to props (mirrors the B4 transactions split).
 *
 * Sortable columns are intentionally NOT implemented: the backend
 * `/api/work-orders` endpoint doesn't expose a `sort` query param; rows
 * are rendered in backend order (newest first by `created_at`). If
 * sorting is wanted later, that's an API change first — captured under
 * TBD-W3-WO in the spec.
 */
export function WoListTable({ workOrders, total, page, pageSize, onPageChange }: WoListTableProps) {
  if (workOrders.length === 0) {
    return <EmptyState icon={Wrench} title={messages.workOrders.empty} />
  }

  return (
    <div className="overflow-hidden rounded-lg border border-border bg-card">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>{messages.workOrders.columns.number}</TableHead>
            <TableHead>{messages.workOrders.columns.type}</TableHead>
            <TableHead>{messages.workOrders.columns.workDate}</TableHead>
            <TableHead>{messages.workOrders.columns.status}</TableHead>
            <TableHead>{messages.workOrders.columns.postedAt}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {workOrders.map((wo) => (
            <WoRow key={wo.id} wo={wo} />
          ))}
        </TableBody>
      </Table>
      <InlinePagination total={total} page={page} pageSize={pageSize} onPageChange={onPageChange} />
    </div>
  )
}
