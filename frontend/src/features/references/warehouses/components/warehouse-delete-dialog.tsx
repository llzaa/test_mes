import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import type { WarehouseOut } from '@/features/references/api'
import { formatApiError } from '@/lib/api/error'
import { messages } from '@/lib/i18n/messages'
import { useEffect, useState } from 'react'
import { toast } from 'sonner'

import { useDeleteWarehouse } from '../queries/use-warehouse-mutations'

interface Props {
  warehouse: WarehouseOut | null
  open: boolean
  onOpenChange: (open: boolean) => void
}

/**
 * Confirm-delete dialog. Backend `_assert_empty` (T5+) повертає 400 з конкретним
 * полем `warehouse` коли є stock або документи → показуємо inline у dialog
 * (а не лише через toast — fleeting toast легко пропустити).
 */
export function WarehouseDeleteDialog({ warehouse, open, onOpenChange }: Props) {
  const remove = useDeleteWarehouse()
  const m = messages.references.warehouses
  const common = messages.references.common
  const [inlineError, setInlineError] = useState<string | null>(null)

  // Reset inline error every time dialog re-opens for the same / different warehouse.
  useEffect(() => {
    if (open) setInlineError(null)
  }, [open])

  if (!warehouse) return null

  const onConfirm = async () => {
    setInlineError(null)
    try {
      await remove.mutateAsync(warehouse.id)
      toast.success(common.deleted)
      onOpenChange(false)
    } catch (err) {
      const message = formatApiError(err)
      setInlineError(message)
      toast.error(message)
    }
  }

  const confirmCopy = m.deleteConfirm.replace('{name}', warehouse.name)

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>
            <span className="font-mono text-xs text-muted-foreground">{warehouse.code}</span> ·{' '}
            {warehouse.name}
          </DialogTitle>
          <DialogDescription>{confirmCopy}</DialogDescription>
        </DialogHeader>
        {inlineError && (
          <div
            role="alert"
            className="rounded-md border border-destructive/50 bg-destructive/10 px-3 py-2 text-xs text-destructive"
          >
            {inlineError}
          </div>
        )}
        <DialogFooter>
          <Button
            type="button"
            variant="ghost"
            onClick={() => onOpenChange(false)}
            disabled={remove.isPending}
          >
            {common.cancel}
          </Button>
          <Button variant="destructive" onClick={onConfirm} disabled={remove.isPending}>
            {remove.isPending ? common.deleting : common.delete}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
