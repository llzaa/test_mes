import { Button } from '@/components/ui/button'
import { messages } from '@/lib/i18n/messages'
import { ChevronLeft, ChevronRight } from 'lucide-react'

interface InlinePaginationProps {
  total: number
  page: number
  pageSize: number
  onPageChange: (next: number) => void
}

/**
 * Minimal "← prev | X-Y of Z | next →" pager driven by URL state.
 *
 * Briefing intentionally chose this over a full numbered pager — page-level
 * URL coupling already gives shareable/back-button semantics; an over-built
 * paginator just inflates surface area for a v3 read-only screen.
 */
export function InlinePagination({ total, page, pageSize, onPageChange }: InlinePaginationProps) {
  const start = total === 0 ? 0 : (page - 1) * pageSize + 1
  const end = Math.min(page * pageSize, total)
  const lastPage = total === 0 ? 1 : Math.max(1, Math.ceil(total / pageSize))
  const canPrev = page > 1
  const canNext = page < lastPage

  return (
    <div className="flex items-center justify-between gap-3 border-t border-border bg-card px-3 py-2 text-sm text-muted-foreground">
      <div className="font-mono tabular-nums">
        {start}–{end} {messages.inventory.pagination.of} {total}
      </div>
      <div className="flex items-center gap-1">
        <Button
          type="button"
          variant="ghost"
          size="sm"
          aria-label={messages.inventory.pagination.prev}
          disabled={!canPrev}
          onClick={() => canPrev && onPageChange(page - 1)}
        >
          <ChevronLeft size={16} />
          <span>{messages.inventory.pagination.prev}</span>
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="sm"
          aria-label={messages.inventory.pagination.next}
          disabled={!canNext}
          onClick={() => canNext && onPageChange(page + 1)}
        >
          <span>{messages.inventory.pagination.next}</span>
          <ChevronRight size={16} />
        </Button>
      </div>
    </div>
  )
}
