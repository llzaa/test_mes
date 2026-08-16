import type { CutPlanLineOut } from '@/lib/api/generated/types.ts/cutPlanLineOut'
import type { CutPlanPlacementOut } from '@/lib/api/generated/types.ts/cutPlanPlacementOut'
import { formatInteger } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'

/**
 * VIEW-ONLY visualization of a single CutPlan line — placements + tail
 * (remnant + scrap) — as a horizontal proportional bar.
 *
 * MVP cut decision #2: the editor (drag-drop reorder, kerf tweaks) is
 * deferred. This component is render-only and router-free; the parent
 * fetches data and passes it through props.
 *
 * Layout: a flex row where each segment uses `flex: <length>` so widths
 * stay proportional to bar geometry (placement length, remnant, scrap).
 * Same approach as the design bundle's CutPlan.jsx — div-based, not SVG.
 *
 * Click a placement → emit the placement object to the parent. Parent
 * uses this for cross-row highlight (e.g. select a row in the lines
 * table). `selectedPlacementId` drives the visual highlight back.
 *
 * See spec §10.1 TBD-02 for the view-only decision record.
 */
type CutPlanVariant = 'full' | 'compact' | 'preview'

interface CutPlanVizProps {
  /** One CutPlan line with its placements + tail (remnant + scrap). */
  line: CutPlanLineOut
  /** Placements for this line, sorted by sort_order. Parent passes a stable ordered list. */
  placements: readonly CutPlanPlacementOut[]
  variant?: CutPlanVariant
  /** Highlight a placement (called by parent for cross-row selection). */
  selectedPlacementId?: number | null
  /** Click handler — parent uses this to highlight a corresponding row in the lines table. */
  onPlacementClick?: (placement: CutPlanPlacementOut) => void
  className?: string
}

const VARIANT_HEIGHT: Record<CutPlanVariant, string> = {
  full: 'h-10',
  compact: 'h-6',
  preview: 'h-3',
}

const VARIANT_LABEL: Record<CutPlanVariant, string> = {
  full: 'text-[11px] font-medium px-1',
  compact: 'text-[10px]',
  preview: '',
}

// Striped amber pattern for remnant — bundle uses 45deg repeating gradient.
// Encoded as an inline style because Tailwind arbitrary-value syntax for
// `repeating-linear-gradient` with multiple stops gets unwieldy.
const REMNANT_STRIPES =
  'repeating-linear-gradient(45deg, transparent 0 6px, rgba(0,0,0,0.08) 6px 12px)'

export function CutPlanViz({
  line,
  placements,
  variant = 'full',
  selectedPlacementId = null,
  onPlacementClick,
  className,
}: CutPlanVizProps) {
  const hasRemnant = (line.remnant_length_mm ?? 0) > 0
  const hasScrap = (line.scrap_length_mm ?? 0) > 0
  const showLegend = variant === 'full'

  return (
    <div className={cn('w-full', className)} data-slot="cut-plan-viz" data-variant={variant}>
      <div
        className={cn(
          'relative flex w-full items-stretch overflow-hidden rounded border border-border bg-secondary/40',
          VARIANT_HEIGHT[variant],
        )}
      >
        {placements.map((p) => {
          const isSelected = selectedPlacementId === p.id
          return (
            <button
              key={p.id}
              type="button"
              data-segment="placement"
              data-placement-id={p.id}
              data-selected={isSelected ? 'true' : undefined}
              onClick={() => onPlacementClick?.(p)}
              title={`${p.part_code_snapshot} · ${formatInteger(p.part_length_mm)} ${messages.cutPlan.unit}`}
              style={{ flex: p.part_length_mm }}
              className={cn(
                'min-w-0 overflow-hidden whitespace-nowrap',
                'flex items-center justify-center',
                'border-r border-primary-foreground/20 last:border-r-0',
                'bg-primary text-primary-foreground',
                'cursor-pointer transition-[filter,outline] duration-100 hover:brightness-110',
                'focus-visible:outline-none data-[selected=true]:ring-2 data-[selected=true]:ring-inset data-[selected=true]:ring-amber-400',
                VARIANT_LABEL[variant],
              )}
            >
              {variant === 'full' && (
                <span className="truncate font-mono tabular-nums" aria-hidden="true">
                  {p.part_code_snapshot}
                </span>
              )}
              <span className="sr-only">
                {p.part_code_snapshot} {formatInteger(p.part_length_mm)} {messages.cutPlan.unit}
              </span>
            </button>
          )
        })}
        {hasRemnant && line.remnant_length_mm !== null && (
          <div
            data-segment="remnant"
            title={`${messages.cutPlan.segments.remnant} · ${formatInteger(line.remnant_length_mm)} ${messages.cutPlan.unit}`}
            style={{ flex: line.remnant_length_mm, backgroundImage: REMNANT_STRIPES }}
            className="min-w-0 bg-warning/20"
            aria-label={`${messages.cutPlan.segments.remnant} ${formatInteger(line.remnant_length_mm)} ${messages.cutPlan.unit}`}
          />
        )}
        {hasScrap && line.scrap_length_mm !== null && (
          <div
            data-segment="scrap"
            title={`${messages.cutPlan.segments.scrap} · ${formatInteger(line.scrap_length_mm)} ${messages.cutPlan.unit}`}
            style={{ flex: line.scrap_length_mm }}
            className="min-w-0 bg-muted"
            aria-label={`${messages.cutPlan.segments.scrap} ${formatInteger(line.scrap_length_mm)} ${messages.cutPlan.unit}`}
          />
        )}
      </div>
      {showLegend && (
        <div
          className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 font-mono text-[10px] tabular-nums text-muted-foreground"
          data-slot="cut-plan-legend"
        >
          <span className="inline-flex items-center gap-1">
            <span className="inline-block h-2 w-2 rounded-sm bg-primary" aria-hidden="true" />
            {messages.cutPlan.legend.placements} {formatInteger(line.segment_length_mm)}{' '}
            {messages.cutPlan.unit}
          </span>
          {hasRemnant && line.remnant_length_mm !== null && (
            <span className="inline-flex items-center gap-1">
              <span className="inline-block h-2 w-2 rounded-sm bg-warning/20" aria-hidden="true" />
              {messages.cutPlan.legend.remnant} {formatInteger(line.remnant_length_mm)}{' '}
              {messages.cutPlan.unit}
            </span>
          )}
          {hasScrap && line.scrap_length_mm !== null && (
            <span className="inline-flex items-center gap-1">
              <span className="inline-block h-2 w-2 rounded-sm bg-muted" aria-hidden="true" />
              {messages.cutPlan.legend.scrap} {formatInteger(line.scrap_length_mm)}{' '}
              {messages.cutPlan.unit}
            </span>
          )}
          <span className="ms-auto">
            {messages.cutPlan.legend.total} {formatInteger(line.source_length_mm)}{' '}
            {messages.cutPlan.unit}
          </span>
        </div>
      )}
    </div>
  )
}
