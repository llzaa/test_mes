import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { EditActualCell } from '@/features/work-orders/components/edit-actual-cell'
import { InlineCell } from '@/features/work-orders/components/inline-cell'
import { useUpdateOutputLine } from '@/features/work-orders/hooks/use-update-output-line'
import type { WoStatus } from '@/features/work-orders/types'
import { canEditActualQty, canEditPlannedQty } from '@/features/work-orders/utils/can-edit-line'
import type { OutputLineOut } from '@/lib/api/generated/types.ts/outputLineOut'
import { formatNumber } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'

interface OutputLinesTableProps {
  lines: readonly OutputLineOut[]
  workOrderId: number
  woStatus: WoStatus
}

/**
 * Output lines — produced parts/assemblies. Same editing matrix as
 * `issue-lines-table.tsx`.
 */
export function OutputLinesTable({ lines, workOrderId, woStatus }: OutputLinesTableProps) {
  const updateLine = useUpdateOutputLine(workOrderId)

  const editPlanned = canEditPlannedQty(woStatus)
  const editActual = canEditActualQty(woStatus)

  if (lines.length === 0) {
    return (
      <p className="rounded-md border border-dashed px-3 py-6 text-center text-sm text-muted-foreground">
        {messages.workOrders.lineEmpty.output}
      </p>
    )
  }

  return (
    <Table data-slot="output-lines-table">
      <TableHeader>
        <TableRow>
          <TableHead className="w-12">{messages.workOrders.lineColumns.idx}</TableHead>
          <TableHead>{messages.workOrders.lineColumns.part}</TableHead>
          <TableHead className="text-right">{messages.workOrders.lineColumns.planned}</TableHead>
          <TableHead className="text-right">{messages.workOrders.lineColumns.released}</TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {lines.map((line, idx) => (
          <TableRow key={line.id} data-line-id={line.id} data-testid={`output-line-${line.id}`}>
            <TableCell className="font-mono text-xs text-muted-foreground">{idx + 1}</TableCell>
            <TableCell>
              <div className="flex flex-col">
                <span className="font-medium">
                  {line.part_name ?? line.assembly_name ?? (
                    <span className="text-muted-foreground">—</span>
                  )}
                </span>
                {(line.part_code || line.assembly_code) && (
                  <span className="font-mono text-[11px] text-muted-foreground">
                    {line.part_code ?? line.assembly_code}
                  </span>
                )}
              </div>
            </TableCell>
            <TableCell className="text-right">
              <InlineCell<number>
                value={line.quantity}
                disabled={!editPlanned}
                inputMode="decimal"
                align="right"
                aria-label={messages.workOrders.lineColumns.planned}
                format={(v) => formatNumber(v)}
                parse={(raw) => {
                  const n = Number.parseFloat(raw.replace(',', '.'))
                  return Number.isFinite(n) && n > 0 ? n : null
                }}
                onSave={(v) => updateLine.mutateAsync({ lineId: line.id, data: { quantity: v } })}
              />
            </TableCell>
            <TableCell className="text-right">
              {editActual ? (
                <EditActualCell
                  current={line.actual_quantity}
                  format={(n) => formatNumber(n)}
                  qtyLabel={messages.workOrders.editActual.qty}
                  triggerAriaLabel={messages.workOrders.editActual.open}
                  onSubmit={({ qty, reason }) =>
                    updateLine.mutateAsync({
                      lineId: line.id,
                      data: { actual_quantity: qty, reason },
                    })
                  }
                  testId={`output-line-actual-${line.id}`}
                />
              ) : line.actual_quantity == null ? (
                <span className="font-mono tabular-nums text-sm text-muted-foreground">—</span>
              ) : (
                <span className="font-mono tabular-nums text-sm">
                  {formatNumber(line.actual_quantity)}
                </span>
              )}
            </TableCell>
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
