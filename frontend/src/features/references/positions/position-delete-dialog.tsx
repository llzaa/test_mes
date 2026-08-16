import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import type { PositionOut } from '@/features/references/api'
import { formatApiError } from '@/lib/api/error'
import { messages } from '@/lib/i18n/messages'
import { toast } from 'sonner'

import { useDeletePosition } from './use-position-mutations'

interface Props {
  pos: PositionOut | null
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function PositionDeleteDialog({ pos, open, onOpenChange }: Props) {
  const remove = useDeletePosition()
  const m = messages.references
  if (!pos) return null

  const onConfirm = async () => {
    try {
      await remove.mutateAsync(pos.id)
      toast.success(m.common.deleted)
      onOpenChange(false)
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            <span className="font-mono text-xs text-muted-foreground">{pos.code}</span> · {pos.name}
          </DialogTitle>
          <DialogDescription>{m.positions.deleteConfirm}</DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button
            type="button"
            variant="ghost"
            onClick={() => onOpenChange(false)}
            disabled={remove.isPending}
          >
            {m.common.cancel}
          </Button>
          <Button variant="destructive" onClick={onConfirm} disabled={remove.isPending}>
            {remove.isPending ? m.common.deleting : m.common.delete}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
