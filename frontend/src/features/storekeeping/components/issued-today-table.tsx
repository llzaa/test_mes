import { EmptyState } from '@/components/ui/empty-state'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { messages } from '@/lib/i18n/messages'
import { ScrollText } from 'lucide-react'
import type { MaterialIssueOut } from '../types'

function formatTime(iso: string | null): string {
  if (!iso) return '—'
  const d = new Date(iso)
  const hh = String(d.getHours()).padStart(2, '0')
  const mm = String(d.getMinutes()).padStart(2, '0')
  return `${hh}:${mm}`
}

/**
 * "Today" feed — posted Накладні видачі created during the calendar day
 * (server-side filter on `posted_at::date`).
 */
export function IssuedTodayTable({ rows }: { rows: readonly MaterialIssueOut[] }) {
  if (rows.length === 0) {
    return <EmptyState icon={ScrollText} title={messages.storekeeping.today.empty} />
  }

  const cols = messages.storekeeping.today.columns

  return (
    <div className="overflow-hidden rounded-lg border border-border bg-card">
      <Table>
        <TableHeader>
          <TableRow>
            <TableHead>{cols.number}</TableHead>
            <TableHead>{cols.workOrder}</TableHead>
            <TableHead>{cols.recipient}</TableHead>
            <TableHead className="text-right">{cols.lines}</TableHead>
            <TableHead>{cols.time}</TableHead>
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map((note) => (
            <TableRow key={note.id}>
              <TableCell className="font-mono">{note.number}</TableCell>
              <TableCell className="font-mono">WO#{note.work_order_id}</TableCell>
              <TableCell>User#{note.recipient_id}</TableCell>
              <TableCell className="text-right tabular-nums">{note.lines.length}</TableCell>
              <TableCell className="font-mono text-xs">{formatTime(note.posted_at)}</TableCell>
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}
