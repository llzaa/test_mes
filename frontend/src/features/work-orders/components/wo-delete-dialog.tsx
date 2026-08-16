import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { useDeleteWorkOrder } from '@/features/work-orders/hooks/use-delete-wo'
import { deletePreflightQuery } from '@/features/work-orders/queries/delete-preflight-query'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { Suspense, useEffect, useState } from 'react'

/**
 * Delete-WO confirmation dialog (ADR-0004).
 *
 * WO у двостанній моделі (`draft ⇄ posted`) видаляється тільки з `draft`.
 * Перед видаленням викликається backend `delete-preflight`, який повертає
 * `can_delete` + `blockers[]` — список активних залежностей (MIN/GR/PR/
 * cut-plan тощо). UI блокує кнопку confirm доки blockers не зникнуть, щоб
 * уникнути серверного 409 «знизу».
 *
 * Suspense boundary вкриває коротке очікування preflight-у. Запит mounts
 * тільки коли `open === true` — закритий dialog не робить round-trip.
 *
 * Після успіху диспатчимо `navigate` назад до списку нарядів проекту —
 * detail-сторінка зникне і invalidate-я карти WO refresh-ить список.
 */
interface WoDeleteDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  workOrderId: number
  projectId: number
}

export function WoDeleteDialog({
  open,
  onOpenChange,
  workOrderId,
  projectId,
}: WoDeleteDialogProps) {
  const deleteMutation = useDeleteWorkOrder()
  const navigate = useNavigate()
  const [preflightBlocked, setPreflightBlocked] = useState(false)

  // Reset blocker gate when the dialog closes так наступний open почне з чистого
  // листа (preflight refetch на staleTime: 0).
  useEffect(() => {
    if (!open) {
      setPreflightBlocked(false)
    }
  }, [open])

  const isPending = deleteMutation.isPending

  const handleSubmit = async () => {
    if (preflightBlocked) return
    try {
      await deleteMutation.mutateAsync({ workOrderId })
      onOpenChange(false)
      await navigate({
        to: '/projects/$projectId/work-orders/',
        params: { projectId },
        search: { page: 1 },
      })
    } catch {
      // Hook surfaces a toast; keep the dialog open for retry.
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (isPending) return
        onOpenChange(next)
      }}
    >
      <DialogContent className="max-w-md" data-slot="wo-delete-dialog">
        <DialogHeader>
          <DialogTitle>{messages.workOrders.confirmDelete.title}</DialogTitle>
          <DialogDescription>{messages.workOrders.confirmDelete.description}</DialogDescription>
        </DialogHeader>

        {open ? (
          <Suspense
            fallback={
              <div className="text-sm text-muted-foreground">
                {messages.workOrders.confirmDelete.preflightLoading}
              </div>
            }
          >
            <DeletePreflightBanner workOrderId={workOrderId} onBlocked={setPreflightBlocked} />
          </Suspense>
        ) : null}

        <DialogFooter>
          <Button
            type="button"
            variant="ghost"
            onClick={() => onOpenChange(false)}
            disabled={isPending}
          >
            {messages.common.close}
          </Button>
          <Button
            type="button"
            variant="destructive"
            data-slot="wo-delete-confirm"
            onClick={() => void handleSubmit()}
            disabled={isPending || preflightBlocked}
          >
            {isPending
              ? messages.workOrders.confirmDelete.pending
              : messages.workOrders.confirmDelete.confirm}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}

// --- Preflight banner -------------------------------------------------------

interface DeletePreflightBannerProps {
  workOrderId: number
  /** Bubble `can_delete === false` so the parent disables the confirm button. */
  onBlocked: (blocked: boolean) => void
}

/**
 * Read-only banner that surfaces blocker rows from the backend's
 * delete-preflight endpoint. Hidden коли WO вільно видаляється
 * (`can_delete === true`).
 */
function DeletePreflightBanner({ workOrderId, onBlocked }: DeletePreflightBannerProps) {
  const { data } = useSuspenseQuery(deletePreflightQuery(workOrderId))

  // Sync the parent gate every time can_delete flips — useEffect ensures
  // the parent always sees the latest preflight result without tear-loops.
  useEffect(() => {
    onBlocked(!data.can_delete)
  }, [data.can_delete, onBlocked])

  if (data.can_delete) return null

  return (
    <div
      className="rounded-md border border-destructive/40 bg-destructive/10 p-3 text-sm"
      data-slot="wo-delete-preflight-banner"
      role="alert"
    >
      <div className="mb-1 font-medium text-destructive">
        {messages.workOrders.confirmDelete.blockerTitle}
      </div>
      <ul className="space-y-1 text-xs text-destructive/90">
        {data.blockers.map((b) => (
          <li key={`${b.type}-${b.label}`}>
            • {b.label} ({b.count})
          </li>
        ))}
      </ul>
    </div>
  )
}
