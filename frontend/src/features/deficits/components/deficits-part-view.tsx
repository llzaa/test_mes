import type { AssemblyNode } from '@/lib/api/generated/types.ts/assemblyNode'
import type { PartInfo } from '@/lib/api/generated/types.ts/partInfo'
import { formatInteger } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { ChevronRight } from 'lucide-react'
import { useMemo, useState } from 'react'
import { collectAllPartBreakdowns } from '../lib/part-views'
import {
  HEADER_LABEL_OFFSET,
  RowCount,
  SUBROW_LABEL_INDENT,
  VIEW_HEADER_CLASS,
  VIEW_SUBROW_CLASS,
  ViewShell,
} from './deficit-view-chrome'

interface DeficitsPartViewProps {
  /** Selected parts (from parts_index), pre-narrowed by query / deficit-only. */
  parts: readonly PartInfo[]
  tree: readonly AssemblyNode[]
  weightByPartId: ReadonlyMap<number, number>
}

// Canonical grid (see deficit-view-chrome): name | required 6rem | made 5.5rem |
// deficit 6rem | weight 6.5rem — identical numeric tracks to the structure and
// material lenses so columns line up across views. Mobile drops made. The
// per-part assembly count rides beside the name (like the material lens), so
// there is no trailing count column. Mobile drops made.
const GRID_COLS =
  'grid-cols-[minmax(0,1fr)_6rem_5.5rem_6rem_6.5rem] gap-x-2 max-md:grid-cols-[minmax(0,1fr)_5rem_6rem_6rem]'

/**
 * Part-centric view: one compact row per part — name, the assembly count (how
 * many nested breakdown rows it has), and the Потрібно / Зроблено / Не вистачає /
 * Вага numbers on the same line in fixed right-aligned columns — with the
 * per-assembly breakdown collapsible. Weight shows in kg (not tonnes).
 * Expand-/collapse-all toggles every breakdown.
 */
export function DeficitsPartView({ parts, tree, weightByPartId }: DeficitsPartViewProps) {
  const [expanded, setExpanded] = useState<ReadonlySet<number>>(new Set())
  const breakdownByPart = useMemo(() => collectAllPartBreakdowns(tree), [tree])

  const toggle = (id: number) =>
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  const expandAll = () => setExpanded(new Set(parts.map((p) => p.id)))
  const collapseAll = () => setExpanded(new Set())

  return (
    <ViewShell
      toolbar={{
        onExpandAll: expandAll,
        onCollapseAll: collapseAll,
        canExpand: expanded.size < parts.length,
        canCollapse: expanded.size > 0,
      }}
    >
      <div className={cn(VIEW_HEADER_CLASS, GRID_COLS)}>
        <span className={HEADER_LABEL_OFFSET}>{messages.deficits.views.part}</span>
        <span className="text-right">{messages.deficits.columns.required}</span>
        <span className="text-right max-md:hidden">{messages.deficits.columns.made}</span>
        <span className="text-right">{messages.deficits.columns.deficit}</span>
        <span className="text-right">{messages.deficits.views.weight}</span>
      </div>
      {parts.map((p) => {
        const breakdown = breakdownByPart.get(p.id) ?? []
        const isOpen = expanded.has(p.id)
        const deficitKg = Math.round(p.deficit * (weightByPartId.get(p.id) ?? 0))
        return (
          <div key={p.id} className="border-t border-border first:border-t-0">
            <button
              type="button"
              onClick={() => toggle(p.id)}
              aria-expanded={isOpen}
              className={cn(
                'grid w-full items-center border-l-2 border-l-transparent px-4 py-2.5 text-left font-mono text-xs tabular-nums transition-colors hover:bg-muted/50',
                GRID_COLS,
                p.deficit > 0 && 'border-l-destructive bg-destructive/5 hover:bg-destructive/10',
              )}
            >
              <span className="flex min-w-0 items-center gap-2">
                <ChevronRight
                  className={cn(
                    'size-3.5 shrink-0 text-muted-foreground transition-transform',
                    isOpen && 'rotate-90',
                  )}
                  aria-hidden
                />
                <span className="truncate font-sans text-sm font-medium text-foreground">
                  {p.name}
                </span>
                <RowCount value={breakdown.length} />
              </span>
              <span className="text-right">{formatInteger(p.required)}</span>
              <span className="text-right max-md:hidden">{formatInteger(p.made)}</span>
              <span className={cn('text-right', p.deficit > 0 && 'font-semibold text-destructive')}>
                {formatInteger(p.deficit)}
              </span>
              <span className={cn('text-right', deficitKg > 0 && 'text-destructive')}>
                {deficitKg > 0
                  ? messages.deficits.views.weightKg.replace('{kg}', formatInteger(deficitKg))
                  : '—'}
              </span>
            </button>
            {isOpen ? (
              breakdown.length === 0 ? (
                <div className="border-t border-border/50 bg-muted/30 px-4 py-2 pl-11 text-xs text-muted-foreground">
                  {messages.deficits.views.noAssemblies}
                </div>
              ) : (
                // Per-assembly breakdown as indented child rows in the same grid —
                // only «Потрібно» is meaningful per occurrence (made/deficit/weight
                // are project-wide, so they show «—» to keep the columns aligned).
                breakdown.map((occ) => (
                  <div key={occ.assemblyId} className={cn(VIEW_SUBROW_CLASS, GRID_COLS)}>
                    <span className={cn('flex min-w-0 items-center gap-2', SUBROW_LABEL_INDENT)}>
                      <span className="truncate font-sans text-foreground">{occ.assemblyName}</span>
                    </span>
                    <span className="text-right">{formatInteger(occ.required)}</span>
                    <span className="text-right text-muted-foreground/50 max-md:hidden">—</span>
                    <span className="text-right text-muted-foreground/50">—</span>
                    <span className="text-right text-muted-foreground/50">—</span>
                  </div>
                ))
              )
            ) : null}
          </div>
        )
      })}
    </ViewShell>
  )
}
