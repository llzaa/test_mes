import { Button } from '@/components/ui/button'
import { EmptyState } from '@/components/ui/empty-state'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { formatDateOnly, formatNumber } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { Truck } from 'lucide-react'
import { useState } from 'react'
import type { PendingWO } from '../types'
import { MaterialIssueDialog } from './material-issue-dialog'

/**
 * Pending queue — work orders in `ISSUED` state with at least one active
 * reservation. Clicking "Видати" opens the issue dialog for that WO.
 */
export function PendingQueueTable({ rows }: { rows: readonly PendingWO[] }) {
  const [selected, setSelected] = useState<{ wo: number; project: number } | null>(null)

  if (rows.length === 0) {
    return <EmptyState icon={Truck} title={messages.storekeeping.pending.empty} />
  }

  const cols = messages.storekeeping.pending.columns

  return (
    <>
      <div className="overflow-hidden rounded-lg border border-border bg-card">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{cols.number}</TableHead>
              <TableHead>{cols.project}</TableHead>
              <TableHead>{cols.workDate}</TableHead>
              <TableHead className="text-right">{cols.lines}</TableHead>
              <TableHead className="text-right">{cols.remaining}</TableHead>
              <TableHead>{cols.action}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map((row) => (
              <TableRow key={row.work_order_id}>
                <TableCell className="font-mono">{row.work_order_number}</TableCell>
                <TableCell>{row.project_name}</TableCell>
                <TableCell>{formatDateOnly(new Date(row.work_date))}</TableCell>
                <TableCell className="text-right tabular-nums">{row.lines_count}</TableCell>
                <TableCell className="text-right tabular-nums">
                  {formatNumber(row.remaining_qty)}
                </TableCell>
                <TableCell>
                  <Button
                    size="sm"
                    onClick={() => setSelected({ wo: row.work_order_id, project: row.project_id })}
                  >
                    {messages.storekeeping.pending.issueButton}
                  </Button>
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      {selected !== null && (
        <MaterialIssueDialog
          workOrderId={selected.wo}
          projectId={selected.project}
          onClose={() => setSelected(null)}
        />
      )}
    </>
  )
}
