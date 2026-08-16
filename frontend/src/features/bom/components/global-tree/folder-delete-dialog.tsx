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
import { toast } from 'sonner'

import { useDeleteGroupGlobal } from '../../queries/global-mutations'

interface Props {
  open: boolean
  folderId: number | null
  folderLabel: string | null
  onOpenChange: (open: boolean) => void
  /** Fires after a successful delete (mutation resolved, toast shown). */
  onDeleted?: () => void
}

/**
 * Delete-group confirmation. Backend's `delete_group_with_orphan_up` reparents
 * children/items to the parent, so the user keeps their work — we still
 * confirm so accidental clicks don't reorganise the tree silently.
 */
export function FolderDeleteDialog({
  open,
  folderId,
  folderLabel,
  onOpenChange,
  onDeleted,
}: Props) {
  const del = useDeleteGroupGlobal()
  if (folderId == null) return null

  const onConfirm = async () => {
    try {
      await del.mutateAsync(folderId)
      toast.success(messages.bom.inspector.delete.toastDeleted)
      onOpenChange(false)
      onDeleted?.()
    } catch (err) {
      toast.error(err instanceof Error ? err.message : messages.bom.inspector.delete.toastError)
    }
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>Видалити папку?</DialogTitle>
          <DialogDescription>
            <span className="font-mono text-xs">{folderLabel ?? `#${folderId}`}</span> — вміст і
            підпапки буде переміщено до батьківської папки. Дію не можна скасувати.
          </DialogDescription>
        </DialogHeader>
        <DialogFooter>
          <Button
            type="button"
            variant="ghost"
            onClick={() => onOpenChange(false)}
            disabled={del.isPending}
          >
            {messages.common.cancel}
          </Button>
          <Button type="button" variant="destructive" onClick={onConfirm} disabled={del.isPending}>
            {messages.common.delete}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
