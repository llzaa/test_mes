import { Badge } from '@/components/ui/badge'
import { EmptyState } from '@/components/ui/empty-state'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import type { StockReceiptOut } from '@/lib/api/generated/types.ts/stockReceiptOut'
import { formatDate, formatNumber } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { Link } from '@tanstack/react-router'
import { Truck } from 'lucide-react'

interface ReceiptsListTableProps {
  receipts: readonly StockReceiptOut[]
  projectId: number
}

/**
 * Read-only receipts list table.
 *
 * Each cell content is wrapped in a `<Link>` so the entire row is a
 * single navigation target — preserves the briefing's "row is a link"
 * UX without duplicating the `<TableRow>` wrapper.
 *
 * T5.1 note: previously used plain `<a href>` due to vitest-browser-react
 * missing RouterContext (useContext(routerContext) returned null). Restored
 * to `<Link>` here; tests now use renderWithRouter() from
 * `@/test/router-stub` to satisfy the context requirement.
 *
 * `total_weight_kg` aggregate is now available via backend annotation (K2a).
 */
export function ReceiptsListTable({ receipts, projectId }: ReceiptsListTableProps) {
  if (receipts.length === 0) {
    return <EmptyState icon={Truck} title={messages.receipts.empty} />
  }

  return (
    <div className="rounded-md border border-border bg-card">
      <Table>
        <TableHeader className="sticky top-0 bg-secondary">
          <TableRow>
            <TableHead>{messages.receipts.columns.id}</TableHead>
            <TableHead>{messages.receipts.columns.title}</TableHead>
            <TableHead>{messages.receipts.columns.documentNumber}</TableHead>
            <TableHead className="text-right">{messages.receipts.columns.positions}</TableHead>
            <TableHead>{messages.receipts.columns.status}</TableHead>
            <TableHead>{messages.receipts.columns.createdAt}</TableHead>
            <TableHead>{messages.receipts.columns.postedAt}</TableHead>
            <TableHead className="text-right">{messages.receipts.columns.totalWeightKg}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {receipts.map((receipt) => (
            <TableRow
              key={receipt.id}
              data-receipt-row-id={receipt.id}
              className="cursor-pointer hover:bg-secondary/50"
            >
              <TableCell className="p-0 font-mono text-xs font-medium">
                <Link
                  to="/projects/$projectId/receipts/$stockReceiptId/"
                  params={{ projectId, stockReceiptId: receipt.id }}
                  className="block px-2 py-2"
                >
                  R-{receipt.id.toString().padStart(4, '0')}
                </Link>
              </TableCell>
              <TableCell className="p-0">
                <Link
                  to="/projects/$projectId/receipts/$stockReceiptId/"
                  params={{ projectId, stockReceiptId: receipt.id }}
                  className="block px-2 py-2"
                >
                  {receipt.title}
                </Link>
              </TableCell>
              <TableCell className="p-0 text-muted-foreground">
                <Link
                  to="/projects/$projectId/receipts/$stockReceiptId/"
                  params={{ projectId, stockReceiptId: receipt.id }}
                  className="block px-2 py-2"
                >
                  {receipt.document_number || '—'}
                </Link>
              </TableCell>
              <TableCell className="p-0 text-right font-mono tabular-nums">
                <Link
                  to="/projects/$projectId/receipts/$stockReceiptId/"
                  params={{ projectId, stockReceiptId: receipt.id }}
                  className="block px-2 py-2"
                >
                  {receipt.lines.length}
                </Link>
              </TableCell>
              <TableCell className="p-0">
                <Link
                  to="/projects/$projectId/receipts/$stockReceiptId/"
                  params={{ projectId, stockReceiptId: receipt.id }}
                  className="block px-2 py-2"
                >
                  <ReceiptStatusBadge status={receipt.status} />
                </Link>
              </TableCell>
              <TableCell className="p-0 text-muted-foreground">
                <Link
                  to="/projects/$projectId/receipts/$stockReceiptId/"
                  params={{ projectId, stockReceiptId: receipt.id }}
                  className="block px-2 py-2"
                >
                  {formatDate(new Date(receipt.created_at))}
                </Link>
              </TableCell>
              <TableCell className="p-0 text-muted-foreground">
                <Link
                  to="/projects/$projectId/receipts/$stockReceiptId/"
                  params={{ projectId, stockReceiptId: receipt.id }}
                  className="block px-2 py-2"
                >
                  {receipt.posted_at ? formatDate(new Date(receipt.posted_at)) : '—'}
                </Link>
              </TableCell>
              <TableCell className="p-0 text-right font-mono tabular-nums text-muted-foreground">
                <Link
                  to="/projects/$projectId/receipts/$stockReceiptId/"
                  params={{ projectId, stockReceiptId: receipt.id }}
                  className="block px-2 py-2"
                >
                  {formatNumber(Number(receipt.total_weight_kg), 2)}
                </Link>
              </TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

interface ReceiptStatusBadgeProps {
  status: string
}

/**
 * Badge for receipt status. Extracted so W4-B15 receipt editor can reuse the
 * same colour palette without re-defining the mapping.
 */
export function ReceiptStatusBadge({ status }: ReceiptStatusBadgeProps) {
  return (
    <Badge className={cn('font-mono uppercase tracking-wide', receiptStatusClass(status))}>
      {receiptStatusLabel(status)}
    </Badge>
  )
}

function receiptStatusLabel(status: string): string {
  switch (status) {
    case 'draft':
      return messages.inventory.badges.draft
    case 'posted':
      return messages.inventory.badges.posted
    default:
      return status
  }
}

function receiptStatusClass(status: string): string {
  switch (status) {
    case 'draft':
      return 'bg-status-draft-bg text-status-draft border border-status-draft/30'
    case 'posted':
      return 'bg-status-posted-bg text-status-posted border border-status-posted/30'
    default:
      return 'bg-secondary text-secondary-foreground'
  }
}
