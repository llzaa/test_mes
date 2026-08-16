import { useState } from 'react'

import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { usePostWorkOrder } from '@/features/work-orders/hooks/use-post-wo'
import { ApiError } from '@/lib/api/error'
import { messages } from '@/lib/i18n/messages'

/**
 * «Провести наряд» — єдиний шлях `draft → posted` у двостанній моделі
 * (ADR-0004). Викликається з rail-у (primary action) на detail-сторінці.
 * Post = видати в роботу, без жодних змін стоку (ADR-0003) — рух матеріалів
 * живе у дочірніх документах (Видачі / Прийоми).
 */
interface Props {
  workOrderId: number
  open: boolean
  onOpenChange: (open: boolean) => void
}

export function WoPostDialog({ workOrderId, open, onOpenChange }: Props) {
  const [nonFieldError, setNonFieldError] = useState<string | null>(null)

  const mutation = usePostWorkOrder(workOrderId)
  const labels = messages.workOrders.confirmPost

  const handleClose = () => {
    setNonFieldError(null)
    onOpenChange(false)
  }

  const onConfirm = async () => {
    setNonFieldError(null)
    try {
      await mutation.mutateAsync({
        workOrderId,
        data: {
          allow_deviation: false,
          deviation_reason: '',
        },
      })
      handleClose()
    } catch (err) {
      if (err instanceof ApiError) {
        const reasonErr = err.errors.deviation_reason?.[0]
        const allowErr = err.errors.allow_deviation?.[0]
        const fallback = err.nonFieldErrors[0] ?? reasonErr ?? allowErr
        setNonFieldError(fallback ?? null)
      }
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (mutation.isPending) return
        if (!next) handleClose()
        else onOpenChange(true)
      }}
    >
      <DialogContent className="max-w-md" data-slot="wo-post-dialog">
        <DialogHeader>
          <DialogTitle>{labels.title}</DialogTitle>
        </DialogHeader>
        {nonFieldError && <p className="text-destructive text-xs">{nonFieldError}</p>}
        <DialogFooter>
          <Button variant="ghost" onClick={handleClose} disabled={mutation.isPending}>
            {labels.cancel}
          </Button>
          <Button data-slot="wo-post-confirm" onClick={onConfirm} disabled={mutation.isPending}>
            {labels.confirm}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
