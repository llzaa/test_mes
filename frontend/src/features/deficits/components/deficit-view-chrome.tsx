import { Button } from '@/components/ui/button'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { Maximize2, Minimize2 } from 'lucide-react'
import type { ReactNode } from 'react'

/**
 * Shared chrome for the three deficit lenses (Структура / По матеріалу / По
 * деталі). Each view kept its own bespoke container, header treatment, padding
 * and a duplicated expand/collapse toolbar; this module is the single source so
 * the three render as one visual family.
 *
 * Tailwind v4 scans raw source for class candidates, so the per-view
 * `grid-cols-[…]` literals can't be assembled from these constants at runtime —
 * they live as full literals in each view. The constants below document the
 * canonical track widths so the numeric columns line up identically across the
 * three views (required / made / deficit / weight / count):
 *
 *   required 6rem · made 5.5rem · deficit 6rem · weight 6.5rem · count 2.75rem
 *
 * Keep the view literals in sync with these comments.
 */

/** Eyebrow header-row styling shared by all three views (inside the card). */
export const VIEW_HEADER_CLASS =
  'grid items-center border-b border-border bg-muted/40 px-4 py-2 text-2xs font-semibold uppercase tracking-wide text-muted-foreground'

/** Card shell — single bordered, lightly elevated surface wrapping the rows. */
export const VIEW_CARD_CLASS = 'overflow-hidden rounded-md border border-border bg-card shadow-sm'

/** Chevron-width left offset so the first header label aligns past the toggle. */
export const HEADER_LABEL_OFFSET = 'pl-[1.375rem]'

/**
 * Expanded breakdown child row. Rendered in the SAME `grid-cols-[…]` track as
 * its parent so the numeric columns stay aligned (the tree-view approach: a
 * drill-down is just indented child rows, not a nested table with its own
 * column geometry). Faint inset tint + lighter weight de-emphasise it under the
 * parent. Apply the view's `GRID_COLS` literal alongside this on each row.
 */
export const VIEW_SUBROW_CLASS =
  'grid items-center border-t border-border/50 bg-muted/30 px-4 py-2 font-mono text-xs tabular-nums'

/** First-cell indent for a child row — one nesting level past the parent label. */
export const SUBROW_LABEL_INDENT = 'pl-7'

/**
 * Informational nested-row count shown beside a row's label (how many child
 * rows it reveals when expanded). Deliberately quiet — parenthesised, smaller
 * and dimmer — so it reads as a meta-annotation, not a data value that competes
 * with the Потрібно/Зроблено/Не вистачає numbers. Used identically by all three
 * lenses. Renders nothing for a zero/absent count.
 */
export function RowCount({ value }: { value: number | null | undefined }) {
  if (!value) return null
  return (
    <span className="shrink-0 font-sans text-2xs font-normal tabular-nums text-muted-foreground/60">
      ({value})
    </span>
  )
}

interface ExpandCollapseToolbarProps {
  onExpandAll: () => void
  onCollapseAll: () => void
  canExpand: boolean
  canCollapse: boolean
}

/** Розгорнути все / Згорнути все — identical across every lens. */
export function ExpandCollapseToolbar({
  onExpandAll,
  onCollapseAll,
  canExpand,
  canCollapse,
}: ExpandCollapseToolbarProps) {
  return (
    <div className="mb-2 flex items-center justify-end gap-1">
      <Button type="button" variant="ghost" size="sm" onClick={onExpandAll} disabled={!canExpand}>
        <Maximize2 size={14} />
        {messages.deficits.actions.expandAll}
      </Button>
      <Button
        type="button"
        variant="ghost"
        size="sm"
        onClick={onCollapseAll}
        disabled={!canCollapse}
      >
        <Minimize2 size={14} />
        {messages.deficits.actions.collapseAll}
      </Button>
    </div>
  )
}

/** Wraps a lens: shared toolbar above, shared card shell around the rows. */
export function ViewShell({
  toolbar,
  children,
}: {
  toolbar: ExpandCollapseToolbarProps
  children: ReactNode
}) {
  return (
    <>
      <ExpandCollapseToolbar {...toolbar} />
      <div className={cn(VIEW_CARD_CLASS)}>{children}</div>
    </>
  )
}
