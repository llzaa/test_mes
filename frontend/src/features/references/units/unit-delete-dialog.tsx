import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { formatApiError } from '@/lib/api/error'
import { messages } from '@/lib/i18n/messages'
import { toast } from 'sonner'

import type { UnitOut } from '@/features/references/api'
import { useDeleteUnit } from './use-unit-mutations'

interface Props {
  unit: UnitOut | null
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function UnitDeleteDialog({ unit, open, onOpenChange }: Props) {
  const remove = useDeleteUnit()
  const m = messages.references
  if (!unit) return null

  const onConfirm = async () => {
    try {
      await remove.mutateAsync(unit.id)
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
            <span className="font-mono text-xs text-muted-foreground">{unit.code}</span> ·{' '}
            {unit.name}
          </DialogTitle>
          <DialogDescription>{m.units.deleteConfirm}</DialogDescription>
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
