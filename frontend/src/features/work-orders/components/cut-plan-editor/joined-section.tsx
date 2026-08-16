import { Button } from '@/components/ui/button'
import { formatInteger } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { ArrowRight, Flame, Trash } from 'lucide-react'
import type { JoinedPart } from '../../types/cut-plan-edit'
import { partTint } from '../../utils/cut-plan-tint'

interface Props {
  joinedParts: readonly JoinedPart[]
  onDelete: (joinId: string) => void
  onHover?: (joinId: string | null) => void
  hoveredJoinId?: string | null
  editing: boolean
}

/** Зварені деталі список — рендериться нижче списку хлистів. */
export function JoinedSection({ joinedParts, onDelete, onHover, hoveredJoinId, editing }: Props) {
  if (joinedParts.length === 0) return null
  return (
    <div className="mt-1 mb-3 rounded-md border border-border bg-secondary/40">
      <div className="flex items-center gap-2 border-b border-border px-3 py-2">
        <Flame className="size-3 text-info" />
        <span className="text-[11px] font-semibold uppercase tracking-wider text-info">
          {messages.cutPlan.editor.joinSectionTitle}
        </span>
        <span className="font-mono text-[11px] text-muted-foreground">
          · {joinedParts.length} {joinedParts.length === 1 ? 'деталь' : 'деталей'}
        </span>
      </div>
      <div>
        {joinedParts.map((j) => {
          const total = j.pieces.reduce((s, p) => s + p.size, 0)
          const isHovered = hoveredJoinId === j.id
          return (
            <div
              key={j.id}
              data-join-id={j.id}
              onMouseEnter={() => onHover?.(j.id)}
              onMouseLeave={() => onHover?.(null)}
              className={cn(
                'flex items-center gap-3.5 border-b border-border px-3.5 py-3 text-xs transition-colors last:border-0',
                isHovered && 'bg-info/10',
              )}
            >
              <span
                className={cn(
                  'inline-flex size-7 shrink-0 items-center justify-center rounded-full border border-info bg-primary/10 font-mono text-[10.5px] font-bold text-info',
                  isHovered && 'shadow-[0_0_12px_var(--color-info)]',
                )}
              >
                {j.id}
              </span>
              <div className="flex flex-1 flex-wrap items-center gap-1.5">
                {j.pieces.map((p, i) => (
                  <span key={`${j.id}-piece-${i}`} className="contents">
                    {i > 0 && (
                      <span className="inline-flex size-5 items-center justify-center rounded-full bg-info/20 text-info">
                        <Flame className="size-2.5" />
                      </span>
                    )}
                    <span className="inline-flex items-center gap-1.5 rounded border border-info/40 bg-info/10 px-2 py-1 font-mono text-[11.5px]">
                      <span className="font-bold text-primary">{p.fromLot}</span>
                      <span className="text-muted-foreground">·</span>
                      <span className="font-semibold">
                        {formatInteger(p.size)}
                        <span className="ml-0.5 text-muted-foreground font-normal">мм</span>
                      </span>
                    </span>
                  </span>
                ))}
                <ArrowRight className="mx-1 size-3 text-muted-foreground" />
                <span className="inline-flex items-center gap-2 rounded border border-primary/40 bg-primary/10 px-2.5 py-1">
                  <span
                    className="size-2 rounded-full ring-2 ring-black/20"
                    style={{ background: partTint(j.partKey) }}
                  />
                  <span className="text-[12.5px] font-semibold">{j.partName}</span>
                  <span className="font-mono text-[11.5px] font-bold text-primary">
                    Σ {formatInteger(total)} мм
                  </span>
                </span>
              </div>
              {editing && (
                <Button
                  variant="ghost"
                  size="icon"
                  className="size-7 text-muted-foreground hover:text-destructive"
                  onClick={() => onDelete(j.id)}
                  title="Розібрати з'єднання"
                >
                  <Trash className="size-3" />
                </Button>
              )}
            </div>
          )
        })}
      </div>
    </div>
  )
}
