import { Button } from '@/components/ui/button'
import { messages } from '@/lib/i18n/messages'
import { ChevronLeft, ChevronRight } from 'lucide-react'

export const PAGE_SIZE_OPTIONS = [50, 100, 200] as const
export type PageSize = (typeof PAGE_SIZE_OPTIONS)[number]

interface Props {
  page: number
  pageSize: number
  total: number
  onPageChange: (next: number) => void
  onPageSizeChange?: (next: PageSize) => void
}

export function StockPagination({ page, pageSize, total, onPageChange, onPageSizeChange }: Props) {
  const totalPages = Math.max(1, Math.ceil(total / pageSize))
  const canPrev = page > 1
  const canNext = page < totalPages

  return (
    <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border bg-card px-4 py-2 text-xs text-muted-foreground">
      <div className="flex items-center gap-4">
        <span className="tabular-nums">{messages.stock.pagination.page(page, totalPages)}</span>
        <span className="tabular-nums">·</span>
        <span className="tabular-nums">{messages.stock.pagination.positions(total)}</span>
      </div>

      <div className="flex items-center gap-3">
        {onPageSizeChange && (
          <label className="inline-flex items-center gap-2">
            <span>{messages.stock.pagination.pageSize}</span>
            <select
              value={pageSize}
              onChange={(e) => onPageSizeChange(Number(e.target.value) as PageSize)}
              className="rounded border border-border bg-background px-2 py-1 text-xs"
            >
              {PAGE_SIZE_OPTIONS.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </label>
        )}
        <div className="flex items-center gap-1">
          <Button
            type="button"
            variant="ghost"
            size="sm"
            disabled={!canPrev}
            onClick={() => onPageChange(page - 1)}
            className="h-7 gap-1 px-2 text-xs"
          >
            <ChevronLeft className="size-3" />
            <span>{messages.stock.pagination.prev}</span>
          </Button>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            disabled={!canNext}
            onClick={() => onPageChange(page + 1)}
            className="h-7 gap-1 px-2 text-xs"
          >
            <span>{messages.stock.pagination.next}</span>
            <ChevronRight className="size-3" />
          </Button>
        </div>
      </div>
    </div>
  )
}
