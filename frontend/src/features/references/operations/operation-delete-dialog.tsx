import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import type { OperationOut } from '@/features/references/api'
import { formatApiError } from '@/lib/api/error'
import { messages } from '@/lib/i18n/messages'
import { toast } from 'sonner'

import { useDeleteOperation } from './use-operation-mutations'

interface Props {
  op: OperationOut | null
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function OperationDeleteDialog({ op, open, onOpenChange }: Props) {
  const remove = useDeleteOperation()
  const m = messages.references
  if (!op) return null

  const onConfirm = async () => {
    try {
      await remove.mutateAsync(op.id)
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
            <span className="font-mono text-xs text-muted-foreground">{op.code}</span> · {op.name}
          </DialogTitle>
          <DialogDescription>{m.operations.deleteConfirm}</DialogDescription>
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
