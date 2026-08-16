import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { Box, ChevronDown, ChevronRight, Circle, FolderOpen, Layers } from 'lucide-react'
import type { TreeRow } from '../hooks/use-tree-flatten'

interface TreeRowProps {
  row: TreeRow
  gridCols: string
  isSelected: boolean
  onSelect: () => void
  onToggle: (key: string) => void
  isFocused?: boolean
}

/** Render a Decimal as a 2-fraction number with thin-space groupings; null
 *  values collapse to em-dash. The page's tabular-nums column keeps everything
 *  aligned regardless of digit count. */
function formatQty(value: number | null): string {
  if (value === null) return '—'
  return value.toLocaleString('uk-UA')
}

function formatWeight(value: number | null): string {
  if (value === null) return '—'
  // For sub-kg values keep up to 2 fraction digits; for ≥10 kg show whole-kg
  // to keep columns tidy. The threshold is heuristic — adjust later if real
  // data demands tighter formatting.
  const fraction = value >= 10 ? 0 : value >= 1 ? 2 : 3
  return value.toLocaleString('uk-UA', {
    minimumFractionDigits: 0,
    maximumFractionDigits: fraction,
  })
}

/**
 * Single read-only tree row for the nomenclature page.
 *
 * Visual conventions:
 *   - 20 px indent per depth level (+ 12 px head padding).
 *   - ASM rows: bold, `Box` icon, primary lime when at depth 0.
 *   - DET rows: `Circle` 10 px dot.
 *   - Material rows: `Layers` 12 px icon, muted code.
 *   - Cyclic rows: italic, muted, no toggle.
 *   - Orphan group: `FolderOpen` icon, muted; only Quantity column shows the
 *     parts count, weight columns empty.
 */
export function TreeRowView({
  row,
  gridCols,
  isSelected,
  onSelect,
  onToggle,
  isFocused,
}: TreeRowProps) {
  const indentPx = row.depth * 20 + 12
  const showToggle = row.hasChildren && row.kind !== 'cyclic'
  const isOrphanGroup = row.isOrphan && row.entityId === -1
  // Orphan group is non-selectable — selecting it would deeplink to a fake
  // entity. Click the toggle (or row body) to expand instead.
  const selectable = !isOrphanGroup

  return (
    <div
      role="treeitem"
      aria-level={row.depth + 1}
      aria-expanded={row.hasChildren ? row.isExpanded : undefined}
      aria-selected={isSelected}
      aria-current={isFocused ? 'true' : undefined}
      data-row-key={row.key}
      data-row-kind={row.kind}
      data-is-active={String(row.isActive)}
      onClick={selectable ? onSelect : () => onToggle(row.key)}
      onKeyDown={(e) => {
        if (e.key === ' ') {
          e.preventDefault()
          if (selectable) onSelect()
          else onToggle(row.key)
        }
      }}
      className={cn(
        'group relative grid cursor-pointer border-b border-border/50 text-sm transition-colors hover:bg-muted/50',
        gridCols,
        isSelected && 'bg-secondary',
        !row.isActive && 'opacity-60',
        isFocused && 'ring-2 ring-ring/60',
      )}
    >
      <div
        className="flex min-w-0 items-center gap-2 px-3 py-1.5"
        style={{ paddingLeft: indentPx }}
      >
        {showToggle ? (
          <button
            type="button"
            aria-label={row.isExpanded ? 'Згорнути' : 'Розгорнути'}
            onClick={(e) => {
              e.stopPropagation()
              onToggle(row.key)
            }}
            className="flex size-5 shrink-0 items-center justify-center rounded text-muted-foreground hover:bg-muted hover:text-foreground"
          >
            {row.isExpanded ? <ChevronDown size={14} /> : <ChevronRight size={14} />}
          </button>
        ) : (
          <span aria-hidden className="size-5 shrink-0" />
        )}
        {isOrphanGroup ? (
          <FolderOpen size={14} className="shrink-0 text-muted-foreground" aria-hidden />
        ) : row.kind === 'asm' || row.kind === 'cyclic' ? (
          <Box
            size={14}
            className={cn('shrink-0', row.depth === 0 ? 'text-primary' : 'text-muted-foreground')}
            aria-hidden
          />
        ) : row.kind === 'material' ? (
          <Layers size={12} className="shrink-0 text-muted-foreground" aria-hidden />
        ) : (
          <Circle size={10} className="shrink-0 text-muted-foreground" aria-hidden />
        )}
        <span
          className={cn(
            'truncate text-sm',
            isOrphanGroup && 'text-foreground',
            !isOrphanGroup && row.kind === 'asm' && 'font-semibold text-foreground',
            row.kind === 'part' && 'text-foreground',
            row.kind === 'material' && 'text-muted-foreground',
            row.kind === 'cyclic' && 'italic text-muted-foreground',
          )}
        >
          {row.name || row.code}
          {row.kind === 'cyclic' && ` (${messages.bom.cyclicRef})`}
        </span>
      </div>
      <div className="flex items-center justify-end px-3 py-1.5 font-mono tabular-nums">
        <span>{formatQty(row.quantity)}</span>
      </div>
      <div className="flex items-center justify-end px-3 py-1.5 font-mono tabular-nums text-muted-foreground">
        <span>{isOrphanGroup ? '' : formatQty(row.quantityTotal)}</span>
      </div>
      <div className="flex items-center justify-end px-3 py-1.5 font-mono tabular-nums text-muted-foreground">
        <span>{isOrphanGroup ? '' : formatWeight(row.weightKg)}</span>
      </div>
    </div>
  )
}
