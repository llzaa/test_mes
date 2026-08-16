import { formatInteger } from '@/lib/format'
import { ArrowRight } from 'lucide-react'

export interface ResizeFb {
  x: number
  y: number
  segLabel: string
  newSize: number
  oldSize: number
  lotId: string
  remnantNow: number
  kerf: number
}

/** Floating tooltip біля курсора підчас drag-resize. Renders nothing on null. */
export function ResizeFeedback({ fb }: { fb: ResizeFb | null }) {
  if (!fb) return null
  const delta = fb.newSize - fb.oldSize
  return (
    <div
      className="pointer-events-none fixed z-50 rounded-md border border-primary bg-background/95 px-2.5 py-2 font-mono text-foreground shadow-lg backdrop-blur"
      style={{ left: fb.x + 14, top: fb.y - 50 }}
    >
      <div className="mb-1 text-[10px] uppercase tracking-wider text-muted-foreground">
        {fb.lotId} · {fb.segLabel}
      </div>
      <div className="flex items-baseline gap-1.5">
        <span className="text-[11px] text-muted-foreground">{formatInteger(fb.oldSize)}</span>
        <ArrowRight className="size-2.5 text-muted-foreground" />
        <span className="text-[15px] font-bold text-primary">{formatInteger(fb.newSize)}</span>
        <span className="text-[10px] text-muted-foreground">мм</span>
        <span
          className={`ml-1 text-[11px] ${
            delta > 0 ? 'text-warning' : delta < 0 ? 'text-info' : 'text-muted-foreground'
          }`}
        >
          {delta > 0 ? '+' : ''}
          {formatInteger(delta)}
        </span>
      </div>
      <div className="mt-1 text-[10.5px] text-muted-foreground">
        залишок <span className="text-warning">{formatInteger(fb.remnantNow)}</span> мм
        {fb.kerf > 0 && <> · керф {fb.kerf}</>}
      </div>
    </div>
  )
}
