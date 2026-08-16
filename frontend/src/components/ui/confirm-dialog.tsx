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
import type { ReactNode } from 'react'

/**
 * Reusable confirmation dialog with three semantic variants:
 *
 *   - `info`        — neutral default; primary button uses brand variant.
 *   - `warning`     — same shape as info but invites a longer description
 *                     so callers can warn about side-effects ("inventory
 *                     mutations will be applied"). The button stays in
 *                     `default` variant — destructive styling is reserved
 *                     for terminal actions.
 *   - `destructive` — primary button switches to `destructive` red.
 *
 * Pending state freezes the entire dialog (prevents `onOpenChange` and
 * disables both buttons) so a user can't double-fire a mutation while
 * the network call is in flight.
 *
 * `description` is `ReactNode` so callers can embed banners (preflight
 * blocker lists, link to docs, etc.) — the wrapper renders it inside
 * a `DialogDescription` via `asChild` only when the description is a
 * string; structured nodes are rendered as a sibling to keep DOM
 * semantics clean.
 */
type ConfirmVariant = 'info' | 'warning' | 'destructive'

interface ConfirmDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  description?: ReactNode
  variant?: ConfirmVariant
  confirmLabel?: string
  cancelLabel?: string
  isPending?: boolean
  /** Disable the confirm button (e.g. preflight failure, missing required input). */
  confirmDisabled?: boolean
  onConfirm: () => void | Promise<void>
  /** Optional extra content (forms, banners) rendered between description and footer. */
  children?: ReactNode
}

export function ConfirmDialog({
  open,
  onOpenChange,
  title,
  description,
  variant = 'info',
  confirmLabel,
  cancelLabel,
  isPending = false,
  confirmDisabled = false,
  onConfirm,
  children,
}: ConfirmDialogProps) {
  const buttonVariant = variant === 'destructive' ? 'destructive' : 'default'

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (isPending) return
        onOpenChange(next)
      }}
    >
      <DialogContent className="max-w-md" data-slot="confirm-dialog" data-variant={variant}>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          {typeof description === 'string' ? (
            <DialogDescription>{description}</DialogDescription>
          ) : (
            description
          )}
        </DialogHeader>
        {children}
        <DialogFooter>
          <Button
            type="button"
            variant="ghost"
            onClick={() => onOpenChange(false)}
            disabled={isPending}
          >
            {cancelLabel ?? messages.common.cancel}
          </Button>
          <Button
            type="button"
            variant={buttonVariant}
            data-slot="confirm-dialog-confirm"
            onClick={() => void onConfirm()}
            disabled={isPending || confirmDisabled}
          >
            {confirmLabel ?? messages.common.confirm}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
