import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { partsStockByWarehouseQuery } from '@/features/work-orders/queries/parts-stock-by-warehouse-query'
import type { WoType } from '@/features/work-orders/types'
import type { IssueLineOut } from '@/lib/api/generated/types.ts/issueLineOut'
import { messages } from '@/lib/i18n/messages'
import { useQuery } from '@tanstack/react-query'

interface IssueLinesTableProps {
  lines: readonly IssueLineOut[]
  woType: WoType
  projectId: number
}

const c = messages.workOrders.lineColumns

/**
 * Issue lines — view-only.
 * - **cutter:** Матеріал / Довжина матеріалу / Кількість / Од.виміру / Склад /
 *   Маркер (Склад+Маркер — поки placeholder).
 * - **welder:** Деталь / Кількість / Од.виміру(шт) / Склад (склади наявних
 *   штук деталі; FIFO візьме звідти на розхідний). Довжина/Маркер прибрані.
 */
export function IssueLinesTable({ lines, woType, projectId }: IssueLinesTableProps) {
  // Склади наявних штук деталей — лише для welder (звідки видавати).
  const stockByWarehouseQ = useQuery({
    ...partsStockByWarehouseQuery(projectId),
    enabled: woType === 'welder',
  })
  const warehousesByPart = new Map<number, string>()
  if (woType === 'welder') {
    for (const row of stockByWarehouseQ.data ?? []) {
      const codes = row.warehouses.map((w) => w.warehouse_code).join(', ')
      if (codes) warehousesByPart.set(row.part_id, codes)
    }
  }

  if (lines.length === 0) {
    return (
      <p className="rounded-md border border-dashed px-3 py-6 text-center text-sm text-muted-foreground">
        {messages.workOrders.lineEmpty.issue}
      </p>
    )
  }

  const isWelder = woType === 'welder'

  return (
    <Table data-slot="issue-lines-table">
      <TableHeader>
        <TableRow>
          <TableHead className="w-12">{c.idx}</TableHead>
          <TableHead>{isWelder ? c.part : c.material}</TableHead>
          {!isWelder && <TableHead className="text-right">{c.materialLength}</TableHead>}
          <TableHead className="text-right">{c.qty}</TableHead>
          <TableHead>{c.unitOfMeasure}</TableHead>
          <TableHead>{c.warehouse}</TableHead>
          {!isWelder && <TableHead>{c.marker}</TableHead>}
        </TableRow>
      </TableHeader>
      <TableBody>
        {lines.map((line, idx) => (
          <TableRow key={line.id} data-line-id={line.id} data-testid={`issue-line-${line.id}`}>
            <TableCell className="font-mono text-xs text-muted-foreground">{idx + 1}</TableCell>
            <TableCell>
              <div className="flex flex-col">
                <span className="font-medium">
                  {line.material_name ?? line.part_name ?? line.assembly_name ?? (
                    <span className="text-muted-foreground">—</span>
                  )}
                </span>
                {(line.material_code || line.part_code || line.assembly_code) && (
                  <span className="font-mono text-[11px] text-muted-foreground">
                    {line.material_code ?? line.part_code ?? line.assembly_code}
                  </span>
                )}
              </div>
            </TableCell>
            {!isWelder && (
              <TableCell className="text-right font-mono tabular-nums text-sm">
                {line.material_length_mm == null ? (
                  <span className="text-muted-foreground">—</span>
                ) : (
                  line.material_length_mm
                )}
              </TableCell>
            )}
            <TableCell className="text-right font-mono tabular-nums text-sm">
              {line.quantity}
            </TableCell>
            <TableCell>
              {isWelder ? (
                'шт'
              ) : line.material_length_mm == null ? (
                <span className="text-muted-foreground">—</span>
              ) : (
                'мм'
              )}
            </TableCell>
            <TableCell>
              {isWelder ? (
                line.part_id != null && warehousesByPart.get(line.part_id) ? (
                  <span className="font-mono text-xs">{warehousesByPart.get(line.part_id)}</span>
                ) : (
                  <span className="text-muted-foreground">—</span>
                )
              ) : (
                <span className="text-muted-foreground">—</span>
              )}
            </TableCell>
            {!isWelder && (
              <TableCell>
                <span className="text-muted-foreground">—</span>
              </TableCell>
            )}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  )
}
