import { Badge } from '@/components/ui/badge'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { formatInteger } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { ChevronDown, ChevronRight, ChevronUp } from 'lucide-react'
import { Fragment, Suspense, type ReactNode } from 'react'
import type { StockListItem } from '../types'

const TYPE_STRIP: Record<StockListItem['item_type'], string> = {
  material: 'bg-muted-foreground/40',
  remnant: 'bg-accent',
  part: 'bg-primary',
  assembly: 'bg-secondary-foreground/60',
}

export type SortBy = 'warehouse' | 'code' | 'name' | 'quantity' | 'size'
export type SortDir = 'asc' | 'desc'

interface Props {
  items: StockListItem[]
  expandedKey: string | null
  onRowExpand: (key: string) => void
  renderExpand: (key: string) => ReactNode
  sortBy: SortBy
  sortDir: SortDir
  onSortChange: (next: { sort_by: SortBy; sort_dir: SortDir }) => void
}

function SortableHead({
  field,
  label,
  align = 'left',
  className,
  sortBy,
  sortDir,
  onClick,
}: {
  field: SortBy
  label: string
  align?: 'left' | 'right'
  className?: string
  sortBy: SortBy
  sortDir: SortDir
  onClick: (field: SortBy) => void
}) {
  const isActive = sortBy === field
  const Arrow = isActive ? (sortDir === 'asc' ? ChevronUp : ChevronDown) : null
  return (
    <TableHead className={className}>
      <button
        type="button"
        onClick={() => onClick(field)}
        className={cn(
          'inline-flex items-center gap-1 transition-colors hover:text-foreground',
          isActive ? 'text-foreground' : 'text-muted-foreground',
          align === 'right' && 'ml-auto',
        )}
      >
        <span>{label}</span>
        {Arrow ? <Arrow className="size-3" /> : <span className="size-3" />}
      </button>
    </TableHead>
  )
}

export function StockTable({
  items,
  expandedKey,
  onRowExpand,
  renderExpand,
  sortBy,
  sortDir,
  onSortChange,
}: Props) {
  const handleSort = (field: SortBy) => {
    if (sortBy === field) {
      onSortChange({ sort_by: field, sort_dir: sortDir === 'asc' ? 'desc' : 'asc' })
    } else {
      onSortChange({ sort_by: field, sort_dir: 'asc' })
    }
  }

  return (
    <div className="overflow-hidden rounded-md border border-border bg-card">
      <Table>
        <TableHeader className="sticky top-0 bg-secondary">
          <TableRow>
            {/* chevron + type-strip column (no header label) */}
            <TableHead className="w-8 p-0" />
            <SortableHead
              field="code"
              label={messages.stock.columns.code}
              sortBy={sortBy}
              sortDir={sortDir}
              onClick={handleSort}
            />
            <SortableHead
              field="name"
              label={messages.stock.columns.name}
              sortBy={sortBy}
              sortDir={sortDir}
              onClick={handleSort}
            />
            <SortableHead
              field="size"
              label={messages.stock.columns.size}
              sortBy={sortBy}
              sortDir={sortDir}
              onClick={handleSort}
            />
            <SortableHead
              field="warehouse"
              label={messages.stock.columns.warehouse}
              sortBy={sortBy}
              sortDir={sortDir}
              onClick={handleSort}
            />
            <SortableHead
              field="quantity"
              label={messages.stock.columns.quantity}
              align="right"
              className="border-l border-border text-right"
              sortBy={sortBy}
              sortDir={sortDir}
              onClick={handleSort}
            />
          </TableRow>
        </TableHeader>
        <TableBody>
          {items.map((row) => {
            const isExpanded = expandedKey === row.key
            return (
              <Fragment key={row.key}>
                <TableRow
                  data-stock-row={row.key}
                  onClick={() => onRowExpand(row.key)}
                  className="group relative cursor-pointer hover:bg-secondary/40"
                >
                  {/* chevron + left-edge type strip */}
                  <TableCell className="relative w-8 p-0 align-middle">
                    <span
                      aria-hidden
                      className={cn(
                        'absolute inset-y-0 left-0 w-[3px] transition-all group-hover:w-[5px]',
                        TYPE_STRIP[row.item_type],
                      )}
                    />
                    <span className="flex h-full items-center justify-center pl-2">
                      <ChevronRight
                        className={cn(
                          'size-3.5 text-muted-foreground transition-transform',
                          isExpanded && 'rotate-90',
                        )}
                      />
                    </span>
                  </TableCell>

                  <TableCell className="font-mono text-xs">
                    <div className="flex flex-col">
                      <span className="text-[10px] uppercase tracking-wider text-muted-foreground">
                        {messages.stock.types[row.item_type]}
                      </span>
                      <span>{row.code}</span>
                    </div>
                  </TableCell>

                  <TableCell>{row.name}</TableCell>

                  <TableCell className="text-muted-foreground tabular-nums">
                    {row.size_mm ? `${row.size_mm} mm` : '—'}
                  </TableCell>

                  <TableCell>
                    <Badge variant="outline" className="font-mono text-xs">
                      {row.warehouse_code ?? '—'}
                    </Badge>
                  </TableCell>

                  <TableCell className="border-l border-border text-right font-mono text-base font-semibold tabular-nums">
                    {formatInteger(row.quantity)}
                  </TableCell>
                </TableRow>

                {isExpanded && (
                  <TableRow>
                    <TableCell colSpan={6} className="bg-secondary/20 px-3 py-3">
                      <Suspense
                        fallback={<div className="text-xs">{messages.stock.expand.loading}</div>}
                      >
                        {renderExpand(row.key)}
                      </Suspense>
                    </TableCell>
                  </TableRow>
                )}
              </Fragment>
            )
          })}
        </TableBody>
      </Table>
    </div>
  )
}
