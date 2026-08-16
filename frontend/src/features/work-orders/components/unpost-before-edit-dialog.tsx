import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { messages } from '@/lib/i18n/messages'
import { useUnpostWorkOrder } from '../hooks/use-unpost-wo'

interface Props {
  open: boolean
  onOpenChange: (open: boolean) => void
  workOrderId: number
  onUnposted: () => void
}

/**
 * Confirm dialog для POSTED WO edit. POST /unpost → onUnposted callback,
 * parent тоді встановлює editingPlan=true. Pattern ADR-0005.
 *
 * Note: ADR-0005 unpost reason is currently optional у backend; we pass
 * 'cut-plan-edit' to leave audit trail у simple_history.
 */
export function UnpostBeforeEditDialog({ open, onOpenChange, workOrderId, onUnposted }: Props) {
  const mutation = useUnpostWorkOrder(workOrderId)
  const handleConfirm = async () => {
    await mutation.mutateAsync({ workOrderId, data: { reason: 'cut-plan-edit' } })
    onOpenChange(false)
    onUnposted()
  }
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{messages.cutPlan.editor.unpostBeforeEditTitle}</DialogTitle>
          <DialogDescription>{messages.cutPlan.editor.unpostBeforeEditBody}</DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            {messages.cutPlan.editor.buttons.cancel}
          </Button>
          <Button onClick={handleConfirm} disabled={mutation.isPending}>
            {messages.cutPlan.editor.unpostBeforeEditConfirm}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
