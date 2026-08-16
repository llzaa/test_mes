import { formatInteger } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { Plus } from 'lucide-react'
import { type MouseEvent as ReactMouseEvent, useEffect, useMemo, useRef, useState } from 'react'
import type { EditableLot, JoinedPart, PlacementSegment } from '../../types/cut-plan-edit'
import {
  applyJoinsToLot,
  borrowedOf,
  placementsOf,
  remnantOf,
  scrapOf,
} from '../../utils/cut-plan-math'
import { partTint } from '../../utils/cut-plan-tint'
import type { ResizeFb } from './resize-feedback'

interface Props {
  lot: EditableLot
  joinedParts: readonly JoinedPart[]
  selectedLabel: string | null
  hoveredJoinId?: string | null
  onSelectSeg: (label: string) => void
  /** Called when user starts a drag-resize on a placement handle (Phase 3). */
  onResize: (label: string, newSize: number) => void
  onClickRemnant: (lot: EditableLot) => void
  onHoverJoin?: (joinId: string | null) => void
  height?: number
  /** Inline error highlight — placement labels у `errorLabels` рендеряться з red ring. */
  errorLabels?: ReadonlySet<string>
  /** Called during drag-resize with live tooltip data; `null` on drag-end. */
  onResizeProgress?: (fb: ResizeFb | null) => void
}

/**
 * Editable bar rendering placement / borrowed / remnant / scrap segments.
 *
 * MVP scope (Task 2.4): click-to-select placement, click-to-add on remnant,
 * borrowed visualization, kerf slivers. Drag-resize handle is added у Task 3.1
 * (Phase 3 polish).
 */
export function EditableCutPlanBar({
  lot,
  joinedParts,
  selectedLabel,
  hoveredJoinId,
  onSelectSeg,
  onResize,
  onClickRemnant,
  onHoverJoin,
  height = 36,
  errorLabels,
  onResizeProgress,
}: Props) {
  const view = useMemo(() => applyJoinsToLot(lot, joinedParts), [lot, joinedParts])
  const placements = placementsOf(view)
  const remnant = remnantOf(view)
  const scrap = scrapOf(view)
  const borrowed = borrowedOf(view)
  const kerf = lot.kerfMm || 0
  const kerfPct = (kerf / lot.sourceLengthMm) * 100
  const [hoverLabel, setHoverLabel] = useState<string | null>(null)

  const barRef = useRef<HTMLDivElement>(null)
  const [resizing, setResizing] = useState<{
    segLabel: string
    startClientX: number
    startSize: number
    neighborSize: number
    lastSize: number
  } | null>(null)

  useEffect(() => {
    if (!resizing) return
    const onMove = (e: MouseEvent) => {
      if (!barRef.current) return
      const rect = barRef.current.getBoundingClientRect()
      const mmPerPx = lot.sourceLengthMm / rect.width
      const deltaPx = e.clientX - resizing.startClientX
      const deltaMm = deltaPx * mmPerPx
      let next = Math.round((resizing.startSize + deltaMm) / 10) * 10
      next = Math.max(50, Math.min(resizing.startSize + resizing.neighborSize, next))
      if (next !== resizing.lastSize) {
        resizing.lastSize = next
        onResize(resizing.segLabel, next)
      }
      onResizeProgress?.({
        x: e.clientX,
        y: e.clientY,
        segLabel: resizing.segLabel,
        newSize: next,
        oldSize: resizing.startSize,
        lotId: lot.id,
        remnantNow: remnant,
        kerf,
      })
    }
    const onUp = () => {
      setResizing(null)
      onResizeProgress?.(null)
    }
    document.body.style.cursor = 'ew-resize'
    window.addEventListener('mousemove', onMove)
    window.addEventListener('mouseup', onUp)
    return () => {
      document.body.style.cursor = ''
      window.removeEventListener('mousemove', onMove)
      window.removeEventListener('mouseup', onUp)
    }
  }, [resizing, lot.sourceLengthMm, lot.id, remnant, kerf, onResize, onResizeProgress])

  return (
    <div className="flex flex-col gap-1">
      <Ruler length={lot.sourceLengthMm} />
      <div
        ref={barRef}
        className="relative flex w-full overflow-visible rounded-md border border-border bg-secondary/40 font-mono select-none"
        style={{ height }}
        data-slot="editable-cut-plan-bar"
        data-lot-id={lot.id}
      >
        {placements.map((seg, i) => (
          <PlacementSeg
            key={seg.label}
            seg={seg}
            lotLength={lot.sourceLengthMm}
            kerfPct={kerf > 0 ? kerfPct : 0}
            isFirst={i === 0}
            isSelected={selectedLabel === seg.label}
            isHovered={hoverLabel === seg.label && selectedLabel !== seg.label}
            isError={errorLabels?.has(seg.label)}
            onSelect={() => onSelectSeg(seg.label)}
            onHover={(h) => setHoverLabel(h ? seg.label : null)}
            onStartResize={(e) =>
              setResizing({
                segLabel: seg.label,
                startClientX: e.clientX,
                startSize: seg.size,
                neighborSize: remnant,
                lastSize: seg.size,
              })
            }
          />
        ))}
        {borrowed.map((seg) => {
          const isHi = hoveredJoinId === seg.joinId
          return (
            <div
              key={`b-${seg.label}`}
              data-segment="borrowed"
              onMouseEnter={() => onHoverJoin?.(seg.joinId)}
              onMouseLeave={() => onHoverJoin?.(null)}
              title={`До зварного: ${seg.partName} · ${formatInteger(seg.size)} мм (з'єднання ${seg.label})`}
              style={{
                flex: seg.size,
                backgroundImage:
                  'repeating-linear-gradient(135deg, var(--color-info, oklch(0.6 0.18 240)) 0 1px, transparent 1px 6px)',
              }}
              className={cn(
                'flex min-w-0 items-center justify-center border-l border-dashed border-info text-xs font-semibold transition-[outline-color,box-shadow]',
                isHi && 'outline outline-2 outline-info',
              )}
            >
              {seg.size / lot.sourceLengthMm > 0.06 && <span>{formatInteger(seg.size)}</span>}
            </div>
          )
        })}
        {remnant > 0 && (
          <button
            type="button"
            data-segment="remnant"
            onClick={() => onClickRemnant(lot)}
            title={`${messages.cutPlan.segments.remnant} ${formatInteger(remnant)} мм — клік щоб додати`}
            style={{
              flex: remnant,
              backgroundImage:
                'repeating-linear-gradient(45deg, rgba(234,179,8,0.18) 0 1px, rgba(234,179,8,0.55) 1px 6px)',
            }}
            className={cn(
              'flex min-w-0 cursor-cell items-center justify-center border-l border-dashed border-warning text-xs font-semibold text-warning transition-colors hover:bg-warning/40',
              placements.length + borrowed.length === 0 && 'border-l-0',
            )}
          >
            {remnant / lot.sourceLengthMm > 0.08 && (
              <span className="inline-flex items-center gap-1">
                <Plus className="size-3" /> {formatInteger(remnant)}
              </span>
            )}
          </button>
        )}
        {scrap > 0 && (
          <div
            data-segment="scrap"
            title={`${messages.cutPlan.segments.scrap} ${formatInteger(scrap)} мм`}
            style={{ flex: scrap }}
            className="min-w-0 border-l border-border bg-muted last:rounded-r-md"
          />
        )}
      </div>
      <BarFooter
        lotId={lot.id}
        sourceLength={lot.sourceLengthMm}
        kerf={kerf}
        placements={placements}
        borrowed={borrowed}
        remnant={remnant}
        scrap={scrap}
      />
    </div>
  )
}

function Ruler({ length }: { length: number }) {
  const ticks: number[] = []
  for (let mm = 0; mm <= length; mm += 1000) ticks.push(mm)
  return (
    <div className="relative h-3.5">
      {ticks.map((mm) => {
        const pct = (mm / length) * 100
        const isEdge = mm === 0 || mm === length
        return (
          <div
            key={mm}
            className={cn(
              'absolute top-0 h-3.5 pl-1 font-mono text-[9px] tabular-nums text-muted-foreground',
              isEdge ? 'border-l border-muted-foreground' : 'border-l border-border',
            )}
            style={{
              left: `${pct}%`,
              transform: pct === 100 ? 'translateX(-100%)' : 'none',
            }}
          >
            {formatInteger(mm)}
          </div>
        )
      })}
    </div>
  )
}

function PlacementSeg({
  seg,
  lotLength,
  kerfPct,
  isFirst,
  isSelected,
  isHovered,
  isError,
  onSelect,
  onHover,
  onStartResize,
}: {
  seg: PlacementSegment
  lotLength: number
  kerfPct: number
  isFirst: boolean
  isSelected: boolean
  isHovered: boolean
  isError?: boolean
  onSelect: () => void
  onHover: (hovered: boolean) => void
  onStartResize?: (e: ReactMouseEvent) => void
}) {
  const widthPct = (seg.size / lotLength) * 100
  const code = seg.partKey || seg.partName.split(/\s+/)[0]
  const tint = partTint(code)
  return (
    <>
      <button
        type="button"
        data-segment="placement"
        data-placement-label={seg.label}
        data-selected={isSelected ? 'true' : undefined}
        onClick={(e) => {
          e.stopPropagation()
          onSelect()
        }}
        onMouseEnter={() => onHover(true)}
        onMouseLeave={() => onHover(false)}
        title={`${seg.partName} · ${seg.size} мм — клік для редагування`}
        style={{ flex: seg.size }}
        className={cn(
          'relative flex min-w-0 cursor-pointer items-center justify-center overflow-hidden text-primary-foreground text-[11px] font-bold',
          'cut-plan-placement-glossy bg-primary transition-[outline-color,filter]',
          isFirst && 'rounded-l-md',
          isSelected &&
            'cut-plan-placement-selected outline outline-2 outline-foreground outline-offset-[-2px] z-30',
          !isSelected && isHovered && 'outline outline-1 outline-white/85 brightness-105 z-20',
          isError && 'outline outline-2 outline-destructive z-40',
        )}
      >
        {widthPct > 4 && (
          <span className="pointer-events-none inline-flex items-center gap-1 truncate px-1">
            {code && widthPct > 6 && (
              <span
                className="size-[7px] shrink-0 rounded-full ring-2 ring-black/25"
                style={{ background: tint }}
                aria-hidden
              />
            )}
            {code && widthPct > 11 && (
              <span className="font-bold opacity-85 whitespace-nowrap text-[9.5px]">{code}</span>
            )}
            <span className="font-mono tabular-nums">{seg.label}</span>
          </span>
        )}
        {(isSelected || isHovered) && onStartResize && (
          // biome-ignore lint/a11y/useKeyWithClickEvents: drag handle uses mousedown; keyboard resize is out of MVP scope (use inspector form instead)
          <div
            onMouseDown={(e) => {
              e.stopPropagation()
              e.preventDefault()
              onStartResize(e)
            }}
            onClick={(e) => e.stopPropagation()}
            title="Перетягніть, щоб змінити довжину"
            className="absolute -right-1.5 -top-0.5 -bottom-0.5 z-30 flex w-3 cursor-ew-resize items-center justify-center"
            style={{ opacity: isSelected ? 1 : 0.5 }}
          >
            <div
              className="h-[110%] w-1 rounded-sm bg-foreground"
              style={{
                boxShadow: isSelected
                  ? '0 0 0 1.5px var(--primary), 0 0 10px var(--primary)'
                  : '0 0 0 1px var(--primary)',
              }}
            />
          </div>
        )}
      </button>
      {kerfPct > 0 && (
        <div
          title={`Керф ${kerfPct.toFixed(2)}% (вирізана пилка)`}
          style={{ flex: kerfPct, minWidth: 2 }}
          className="shrink-0 bg-black/60"
          aria-hidden
        />
      )}
    </>
  )
}

function BarFooter({
  lotId,
  sourceLength,
  kerf,
  placements,
  borrowed,
  remnant,
  scrap,
}: {
  lotId: string
  sourceLength: number
  kerf: number
  placements: PlacementSegment[]
  borrowed: { size: number }[]
  remnant: number
  scrap: number
}) {
  const partsSum = placements.reduce((s, p) => s + p.size, 0)
  const borrowedSum = borrowed.reduce((s, b) => s + b.size, 0)
  return (
    <div className="flex items-center justify-between font-mono text-[10.5px] text-muted-foreground">
      <span className="inline-flex items-center gap-2">
        <span className="font-bold text-primary">{lotId}</span>
        <span>L = {formatInteger(sourceLength)} мм</span>
        {kerf > 0 && (
          <span>
            {messages.cutPlan.editor.hintKerfMm}: {kerf}
          </span>
        )}
      </span>
      <span className="flex items-center gap-3.5">
        <span>
          <span className="text-foreground">parts</span> {formatInteger(partsSum)}
        </span>
        {borrowedSum > 0 && <span className="text-info">joined {formatInteger(borrowedSum)}</span>}
        {remnant > 0 && <span className="text-warning">remnant {formatInteger(remnant)}</span>}
        {scrap > 0 && <span>scrap {formatInteger(scrap)}</span>}
      </span>
    </div>
  )
}
