import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { messages } from '@/lib/i18n/messages'
import { Pencil } from 'lucide-react'
import { useState } from 'react'

/**
 * Shared "edit actual" dialog cell.
 *
 * Used by all four line tables (issue / output / return / task) to capture
 * an actual numeric value plus a mandatory `reason` (backend requires
 * `minLength: 1` — see *ActualIn schemas). The InlineCell primitive can't
 * supply a reason on its own, so this component wraps the qty + reason
 * inputs in a small dialog.
 *
 * Why a dialog and not an inline edit? Two reasons:
 *  - The reason text is meaningful narrative — a row-cell input is too
 *    cramped for it.
 *  - All four line tables follow the same pattern; a shared dialog keeps
 *    the conventions identical and reduces test surface.
 *
 * Stays purely presentational about state — caller owns the mutation. We
 * pass `qty` and `reason` to `onSubmit`; the caller wires whichever
 * `*Actual` hook applies and translates failures to toasts. We close on
 * resolved promise; we keep the dialog open on rejection so the user can
 * correct and retry without re-typing.
 *
 * Quantity validation is intentionally lenient at the UI level: backend
 * mirrors the canonical `>= 0` (or `> 0` for return-line length) rule and
 * is the source of truth. We just guard against NaN / blank locally.
 */
interface EditActualCellProps {
  /** Current persisted value as a number. `null` → "—" placeholder. */
  current: number | null
  /** Format function for displaying the persisted number (uk locale, etc.). */
  format: (n: number) => string
  /** Label for the qty field, e.g. "Фактична кількість". */
  qtyLabel: string
  /** Disabled label suffix appended to the trigger's aria-label, for context. */
  triggerAriaLabel: string
  /** Mode controls qty parsing: integer for hours/qty in some backends; decimal otherwise. */
  qtyMode?: 'numeric' | 'decimal'
  /** Submit handler. Resolves on success, throws on error → dialog stays open. */
  onSubmit: (args: { qty: number; reason: string }) => Promise<unknown>
  /** Test id for the trigger button. */
  testId?: string
}

export function EditActualCell({
  current,
  format,
  qtyLabel,
  triggerAriaLabel,
  qtyMode = 'decimal',
  onSubmit,
  testId,
}: EditActualCellProps) {
  const [open, setOpen] = useState(false)
  const [qtyText, setQtyText] = useState('')
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  const opened = (next: boolean) => {
    setOpen(next)
    if (next) {
      // Seed qty input with the current value so the user sees what's
      // there; reason always starts empty (it's per-edit narrative).
      setQtyText(current == null ? '' : String(current))
      setReason('')
      setError(null)
    }
  }

  const submit = async () => {
    const trimmed = reason.trim()
    if (trimmed.length === 0) {
      setError(messages.workOrders.editActual.reasonRequired)
      return
    }
    const qty = qtyMode === 'numeric' ? Number.parseInt(qtyText, 10) : Number.parseFloat(qtyText)
    if (!Number.isFinite(qty)) {
      setError(messages.workOrders.editActual.qtyInvalid)
      return
    }
    setError(null)
    setPending(true)
    try {
      await onSubmit({ qty, reason: trimmed })
      setOpen(false)
    } catch {
      // Caller surfaces the toast; keep the dialog open so values are not lost.
    } finally {
      setPending(false)
    }
  }

  return (
    <>
      <div className="flex items-center justify-end gap-2">
        <span className="font-mono tabular-nums text-sm">
          {current == null ? '—' : format(current)}
        </span>
        <Button
          type="button"
          variant="ghost"
          size="icon-sm"
          onClick={() => opened(true)}
          aria-label={triggerAriaLabel}
          data-testid={testId}
        >
          <Pencil className="size-3.5" aria-hidden="true" />
        </Button>
      </div>
      <Dialog open={open} onOpenChange={(next) => (pending ? null : opened(next))}>
        <DialogContent className="max-w-sm" data-slot="edit-actual-dialog">
          <DialogHeader>
            <DialogTitle>{messages.workOrders.editActual.title}</DialogTitle>
            <DialogDescription>{messages.workOrders.editActual.reason}</DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <div className="space-y-1.5">
              <Label htmlFor="edit-actual-qty">{qtyLabel}</Label>
              <Input
                id="edit-actual-qty"
                inputMode={qtyMode}
                type="number"
                step={qtyMode === 'numeric' ? '1' : 'any'}
                value={qtyText}
                onChange={(e) => setQtyText(e.target.value)}
                disabled={pending}
              />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="edit-actual-reason">{messages.workOrders.editActual.reason}</Label>
              <Input
                id="edit-actual-reason"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                placeholder={messages.workOrders.editActual.reasonPlaceholder}
                disabled={pending}
                data-testid="edit-actual-reason-input"
              />
              {error && (
                <p className="text-xs text-destructive" role="alert">
                  {error}
                </p>
              )}
            </div>
          </div>
          <DialogFooter>
            <Button type="button" variant="ghost" disabled={pending} onClick={() => opened(false)}>
              {messages.common.cancel}
            </Button>
            <Button
              type="button"
              onClick={submit}
              disabled={pending}
              data-testid="edit-actual-submit"
            >
              {messages.workOrders.editActual.submit}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}
