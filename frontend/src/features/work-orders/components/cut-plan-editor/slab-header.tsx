import { Button } from '@/components/ui/button'
import { formatInteger } from '@/lib/format'
import { Trash } from 'lucide-react'
import type { EditableLot, JoinedPart } from '../../types/cut-plan-edit'
import { applyJoinsToLot, borrowedOf, placementsOf } from '../../utils/cut-plan-math'

interface Props {
  lot: EditableLot
  joinedParts: readonly JoinedPart[]
  onDelete: (lot: EditableLot) => void
}

/** Header per slab з matter id + length + Delete button (тільки коли empty). */
export function SlabHeader({ lot, joinedParts, onDelete }: Props) {
  const view = applyJoinsToLot(lot, joinedParts)
  const placements = placementsOf(view)
  const borrowed = borrowedOf(view)
  const canDelete = placements.length === 0 && borrowed.length === 0
  return (
    <div className="mb-1.5 flex items-center justify-between gap-2 px-0.5">
      <div className="flex items-center gap-2.5">
        <span className="inline-flex items-center rounded border border-primary/40 bg-primary/10 px-2 py-0.5 font-mono text-[11px] font-bold tracking-wide text-primary">
          {lot.id}
        </span>
      </div>
      <div className="flex items-center gap-2.5">
        <div className="font-mono text-[11px] tabular-nums text-muted-foreground">
          L = {formatInteger(lot.sourceLengthMm)} мм · {placements.length} placements
        </div>
        {canDelete && (
          <Button
            size="sm"
            variant="ghost"
            className="h-6 px-2 text-[11px] text-muted-foreground hover:text-destructive"
            onClick={(e) => {
              e.stopPropagation()
              onDelete(lot)
            }}
          >
            <Trash className="mr-1 size-3" /> Видалити
          </Button>
        )}
      </div>
    </div>
  )
}
