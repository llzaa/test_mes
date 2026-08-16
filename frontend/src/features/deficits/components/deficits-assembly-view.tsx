import type { AssemblyInfo } from '@/lib/api/generated/types.ts/assemblyInfo'
import { formatInteger } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { ChevronRight } from 'lucide-react'
import { useState } from 'react'
import {
  HEADER_LABEL_OFFSET,
  RowCount,
  SUBROW_LABEL_INDENT,
  VIEW_HEADER_CLASS,
  ViewShell,
} from './deficit-view-chrome'

interface DeficitsAssemblyViewProps {
  /** Assemblies (from assemblies_index), pre-narrowed by query / still-needed. */
  rows: readonly AssemblyInfo[]
}

// Numeric tracks share widths with the other lenses so columns read consistently:
// name | required 6rem | on-stock 5.5rem | still-needed 6rem | buildable 7rem.
const GRID_COLS =
  'grid-cols-[minmax(0,1fr)_6rem_5.5rem_6rem_7rem] gap-x-2 max-md:grid-cols-[minmax(0,1fr)_5rem_6rem_6rem]'

/**
 * Assembly-centric («По вузлах») lens — flat list of every assembly answering
 * the operational question «which вузли can I assemble right now». Columns:
 * Потрібно (planned) / Вже є (on stock now) / Ще треба / Можна зібрати (one-level
 * buildable from on-stock direct components). Expanding a row reveals every
 * direct component (parts / sub-assemblies) with «треба ×N · на складі M» —
 * short components (available < needed) are highlighted, so it is clear exactly
 * what blocks assembly even when several components are missing.
 */
export function DeficitsAssemblyView({ rows }: DeficitsAssemblyViewProps) {
  const [expanded, setExpanded] = useState<ReadonlySet<number>>(new Set())
  const toggle = (id: number) =>
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  const expandAll = () => setExpanded(new Set(rows.map((r) => r.id)))
  const collapseAll = () => setExpanded(new Set())

  return (
    <ViewShell
      toolbar={{
        onExpandAll: expandAll,
        onCollapseAll: collapseAll,
        canExpand: expanded.size < rows.length,
        canCollapse: expanded.size > 0,
      }}
    >
      <div className={cn(VIEW_HEADER_CLASS, GRID_COLS)}>
        <span className={HEADER_LABEL_OFFSET}>{messages.deficits.views.assembly}</span>
        <span className="text-right">{messages.deficits.columns.required}</span>
        <span className="text-right max-md:hidden">{messages.deficits.columns.onStock}</span>
        <span className="text-right">{messages.deficits.columns.stillNeeded}</span>
        <span className="text-right">{messages.deficits.columns.buildable}</span>
      </div>
      {rows.map((a) => {
        const isOpen = expanded.has(a.id)
        const components = a.components ?? []
        return (
          <div key={a.id} className="border-t border-border first:border-t-0">
            <button
              type="button"
              onClick={() => toggle(a.id)}
              aria-expanded={isOpen}
              className={cn(
                'grid w-full items-center border-l-2 border-l-transparent px-4 py-2.5 text-left font-mono text-xs tabular-nums transition-colors hover:bg-muted/50',
                GRID_COLS,
                a.still_needed > 0 &&
                  'border-l-destructive bg-destructive/5 hover:bg-destructive/10',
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
                  {a.name}
                </span>
                <RowCount value={a.child_count} />
              </span>
              <span className="text-right">{formatInteger(a.required)}</span>
              <span className="text-right max-md:hidden">{formatInteger(a.on_stock)}</span>
              <span
                className={cn('text-right', a.still_needed > 0 && 'font-semibold text-destructive')}
              >
                {formatInteger(a.still_needed)}
              </span>
              <span
                className={cn(
                  'text-right',
                  a.buildable > 0 ? 'font-semibold text-status-success' : 'text-muted-foreground',
                )}
              >
                {formatInteger(a.buildable)}
              </span>
            </button>
            {isOpen ? (
              components.length === 0 ? (
                <div className="border-t border-border/50 bg-muted/30 px-4 py-2 pl-11 text-xs text-muted-foreground">
                  {messages.deficits.views.noComponents}
                </div>
              ) : (
                // Direct components in the SAME column grid as the parent:
                // needed-per-unit → Потрібно, on-stock → Вже є (red when short).
                // Short ones (на складі < треба) reveal exactly what blocks the
                // вузол, even when several components are missing.
                components.map((c) => {
                  const short = c.available < c.needed_per_unit
                  return (
                    <div
                      key={`${c.kind}-${c.code}`}
                      className={cn(
                        'grid items-center border-t border-border/50 bg-muted/30 px-4 py-2 font-mono text-xs tabular-nums',
                        GRID_COLS,
                      )}
                    >
                      <span className={cn('flex min-w-0 items-center gap-2', SUBROW_LABEL_INDENT)}>
                        <span className="text-muted-foreground">{c.code}</span>
                        <span className="truncate font-sans text-foreground">{c.name}</span>
                      </span>
                      <span className="text-right">{formatInteger(c.needed_per_unit)}</span>
                      <span
                        className={cn(
                          'text-right max-md:hidden',
                          short && 'font-semibold text-destructive',
                        )}
                      >
                        {formatInteger(c.available)}
                      </span>
                      <span className="text-right text-muted-foreground/50">—</span>
                      <span className="text-right text-muted-foreground/50">—</span>
                    </div>
                  )
                })
              )
            ) : null}
          </div>
        )
      })}
    </ViewShell>
  )
}
