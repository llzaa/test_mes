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
import { useState } from 'react'
import { toast } from 'sonner'

import {
  useDeleteAssemblyGlobal,
  useDeleteMaterialGlobal,
  useDeletePartGlobal,
} from '../../queries/global-mutations'

export type DeleteTarget =
  | { kind: 'assembly'; id: number; projectId: number; code: string; name: string }
  | { kind: 'part'; id: number; projectId: number; code: string; name: string }
  | { kind: 'material'; id: number; code: string; name: string }

interface Props {
  open: boolean
  target: DeleteTarget | null
  onOpenChange: (open: boolean) => void
  /** Fires after a successful delete (mutation resolved, toast shown). */
  onDeleted?: () => void
}

const TITLE: Record<DeleteTarget['kind'], string> = {
  assembly: 'Видалити вузол?',
  part: 'Видалити деталь?',
  material: 'Видалити матеріал?',
}

/**
 * Confirm-then-delete dialog shared by Material / Part / Assembly rows in the
 * global Nomenclature page. Backend returns 409 with a `non_field_errors`
 * message when refs block deletion — surfaced as a destructive toast.
 *
 * All three delete hooks invalidate the global tree + per-project tree +
 * the single-entity query key so the inspector can't show stale data after.
 */
export function EntityDeleteDialog({ open, target, onOpenChange, onDeleted }: Props) {
  const delMaterial = useDeleteMaterialGlobal()
  const delPart = useDeletePartGlobal()
  const delAssembly = useDeleteAssemblyGlobal()
  const [pending, setPending] = useState(false)

  if (target == null) return null

  const onConfirm = async () => {
    setPending(true)
    try {
      if (target.kind === 'material') {
        await delMaterial.mutateAsync({ materialId: target.id })
      } else if (target.kind === 'part') {
        await delPart.mutateAsync({ projectId: target.projectId, partId: target.id })
      } else {
        await delAssembly.mutateAsync({
          projectId: target.projectId,
          assemblyId: target.id,
        })
      }
      toast.success(messages.bom.inspector.delete.toastDeleted)
      onOpenChange(false)
      onDeleted?.()
    } catch (err) {
      toast.error(formatApiError(err))
    } finally {
      setPending(false)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{TITLE[target.kind]}</DialogTitle>
          <DialogDescription>
            <span className="font-mono text-xs">{target.code}</span>
            {target.name ? ` · ${target.name}` : null}. Дію не можна скасувати. Якщо запис
            використовується десь у системі — видалення буде заблоковано.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button
            type="button"
            variant="ghost"
            onClick={() => onOpenChange(false)}
            disabled={pending}
          >
            {messages.common.cancel}
          </Button>
          <Button type="button" variant="destructive" onClick={onConfirm} disabled={pending}>
            {messages.common.delete}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
