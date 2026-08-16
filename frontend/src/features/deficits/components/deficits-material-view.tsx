import type { MaterialOut } from '@/lib/api/generated/types.ts/materialOut'
import type { PartInfo } from '@/lib/api/generated/types.ts/partInfo'
import { formatInteger, formatMaterial } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { ChevronRight } from 'lucide-react'
import { useMemo, useState } from 'react'
import { aggregateParts } from '../lib/part-views'
import {
  HEADER_LABEL_OFFSET,
  RowCount,
  SUBROW_LABEL_INDENT,
  VIEW_HEADER_CLASS,
  VIEW_SUBROW_CLASS,
  ViewShell,
} from './deficit-view-chrome'

interface DeficitsMaterialViewProps {
  /** Parts (from parts_index) made from the selected material(s), pre-narrowed. */
  rows: readonly PartInfo[]
  weightByPartId: ReadonlyMap<number, number>
  materialByCode?: ReadonlyMap<string, MaterialOut>
}

// Canonical grid (see deficit-view-chrome): name | required 6rem | made 5.5rem |
// deficit 6rem | weight 6.5rem — numeric tracks identical to the tree and part
// lenses so columns line up across views. Mobile drops made.
const GRID_COLS =
  'grid-cols-[minmax(0,1fr)_6rem_5.5rem_6rem_6.5rem] gap-x-2 max-md:grid-cols-[minmax(0,1fr)_5rem_6rem_6rem]'

function materialLabel(
  code: string,
  materialByCode: ReadonlyMap<string, MaterialOut> | undefined,
): string {
  const m = materialByCode?.get(code)
  return m ? formatMaterial(m) : code
}

/**
 * Material-centric view: one continuous card whose rows are collapsible material
 * groups. Each group header shows the project-wide totals (Потрібно / Зроблено /
 * Не вистачає / Вага) in the shared aligned columns; expand reveals the per-part
 * breakdown inline. Expand-/collapse-all toggles every group.
 */
export function DeficitsMaterialView({
  rows,
  weightByPartId,
  materialByCode,
}: DeficitsMaterialViewProps) {
  // Group parts by their material code (handles one or several selected materials).
  const byMaterial = useMemo(() => {
    const m = new Map<string, PartInfo[]>()
    for (const p of rows) {
      const list = m.get(p.material_code)
      if (list) list.push(p)
      else m.set(p.material_code, [p])
    }
    return m
  }, [rows])
  const materialCodes = useMemo(
    () => [...byMaterial.keys()].sort((a, b) => a.localeCompare(b)),
    [byMaterial],
  )

  const [expanded, setExpanded] = useState<ReadonlySet<string>>(new Set())
  const toggle = (code: string) =>
    setExpanded((prev) => {
      const next = new Set(prev)
      if (next.has(code)) next.delete(code)
      else next.add(code)
      return next
    })
  const expandAll = () => setExpanded(new Set(materialCodes))
  const collapseAll = () => setExpanded(new Set())

  return (
    <ViewShell
      toolbar={{
        onExpandAll: expandAll,
        onCollapseAll: collapseAll,
        canExpand: expanded.size < materialCodes.length,
        canCollapse: expanded.size > 0,
      }}
    >
      <div className={cn(VIEW_HEADER_CLASS, GRID_COLS)}>
        <span className={HEADER_LABEL_OFFSET}>{messages.deficits.views.material}</span>
        <span className="text-right">{messages.deficits.columns.required}</span>
        <span className="text-right max-md:hidden">{messages.deficits.columns.made}</span>
        <span className="text-right">{messages.deficits.columns.deficit}</span>
        <span className="text-right">{messages.deficits.views.weight}</span>
      </div>
      {materialCodes.map((code) => {
        const parts = byMaterial.get(code) ?? []
        const total = aggregateParts(parts, weightByPartId)
        const deficitKg = Math.round(total.deficitWeightKg)
        const isOpen = expanded.has(code)
        return (
          <div key={code} className="border-t border-border first:border-t-0">
            <button
              type="button"
              onClick={() => toggle(code)}
              aria-expanded={isOpen}
              className={cn(
                'grid w-full items-center border-l-2 border-l-transparent px-4 py-2.5 text-left font-mono text-xs tabular-nums transition-colors hover:bg-muted/50',
                GRID_COLS,
                total.deficit > 0 &&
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
                  {materialLabel(code, materialByCode)}
                </span>
                <RowCount value={parts.length} />
              </span>
              <span className="text-right">{formatInteger(total.required)}</span>
              <span className="text-right max-md:hidden">{formatInteger(total.made)}</span>
              <span
                className={cn('text-right', total.deficit > 0 && 'font-semibold text-destructive')}
              >
                {formatInteger(total.deficit)}
              </span>
              <span className={cn('text-right', deficitKg > 0 && 'text-destructive')}>
                {deficitKg > 0
                  ? messages.deficits.views.weightKg.replace('{kg}', formatInteger(deficitKg))
                  : '—'}
              </span>
            </button>
            {isOpen
              ? // Per-part breakdown as indented child rows in the same grid, so
                // потрібно / зроблено / не вистачає / вага line up under the group header.
                parts.map((p) => {
                  const partDeficitKg = Math.round(p.deficit * (weightByPartId.get(p.id) ?? 0))
                  return (
                    <div key={p.id} className={cn(VIEW_SUBROW_CLASS, GRID_COLS)}>
                      <span className={cn('flex min-w-0 items-center gap-2', SUBROW_LABEL_INDENT)}>
                        <span className="truncate font-sans text-foreground">{p.name}</span>
                      </span>
                      <span className="text-right">{formatInteger(p.required)}</span>
                      <span className="text-right max-md:hidden">{formatInteger(p.made)}</span>
                      <span
                        className={cn(
                          'text-right',
                          p.deficit > 0 && 'font-medium text-destructive',
                        )}
                      >
                        {formatInteger(p.deficit)}
                      </span>
                      <span
                        className={cn(
                          'text-right text-muted-foreground',
                          partDeficitKg > 0 && 'text-destructive',
                        )}
                      >
                        {partDeficitKg > 0
                          ? messages.deficits.views.weightKg.replace(
                              '{kg}',
                              formatInteger(partDeficitKg),
                            )
                          : '—'}
                      </span>
                    </div>
                  )
                })
              : null}
          </div>
        )
      })}
    </ViewShell>
  )
}
