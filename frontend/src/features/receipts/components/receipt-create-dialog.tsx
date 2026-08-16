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
import { useCreateReceipt } from '@/features/receipts/hooks/use-create-receipt'
import { ApiError } from '@/lib/api/error'
import type { StockReceiptOut } from '@/lib/api/generated/types.ts/stockReceiptOut'
import { messages } from '@/lib/i18n/messages'
import { zodResolver } from '@hookform/resolvers/zod'
import { format } from 'date-fns'
import { uk } from 'date-fns/locale'
import { Loader2 } from 'lucide-react'
import { useEffect } from 'react'
import { type FieldPath, useForm } from 'react-hook-form'
import { toast } from 'sonner'
import { z } from 'zod'

const schema = z.object({
  title: z.string().trim().min(1, messages.receipts.createDialog.titleRequired),
  document_number: z.string(),
  notes: z.string(),
})

type ReceiptCreateInput = z.infer<typeof schema>

interface ReceiptCreateDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  projectId: number
  /** Called after a successful create so the parent can navigate. */
  onCreated?: (receipt: StockReceiptOut) => void
}

/**
 * Create-Receipt dialog — wraps a 3-field RHF form (title, document_number,
 * notes) over `useCreateReceipt`. Title pre-fills with `Прихід <today>` to
 * cut common-case typing; field is still required so an emptied value
 * re-prompts. Server-side 422 errors are mapped back to fields; non-field
 * errors surface as a toast and the dialog stays open for retry.
 *
 * Mirrors the wo-create-popover error-handling shape; uses Dialog (not
 * Popover) because of the multi-line `notes` textarea and to align with
 * other receipts dialogs (`cancel-receipt-dialog`).
 */
export function ReceiptCreateDialog({
  open,
  onOpenChange,
  projectId,
  onCreated,
}: ReceiptCreateDialogProps) {
  const defaultTitle = `Прихід ${format(new Date(), 'dd.MM.yyyy', { locale: uk })}`

  const {
    register,
    handleSubmit,
    setError,
    reset,
    formState: { errors },
  } = useForm<ReceiptCreateInput>({
    resolver: zodResolver(schema),
    defaultValues: {
      title: defaultTitle,
      document_number: '',
      notes: '',
    },
  })

  // Re-seed the title each time the dialog opens so a stale yesterday's
  // default never leaks across sessions.
  useEffect(() => {
    if (open) {
      reset({
        title: `Прихід ${format(new Date(), 'dd.MM.yyyy', { locale: uk })}`,
        document_number: '',
        notes: '',
      })
    }
  }, [open, reset])

  const mutation = useCreateReceipt({
    onSuccess: (receipt) => {
      reset()
      onOpenChange(false)
      toast.success(messages.receipts.createDialog.success)
      onCreated?.(receipt)
    },
    onError: (err) => {
      if (err instanceof ApiError) {
        let mapped = false
        for (const [field, list] of Object.entries(err.errors)) {
          const msg = list?.[0]
          if (!msg) continue
          if (field === 'title' || field === 'document_number' || field === 'notes') {
            setError(field as FieldPath<ReceiptCreateInput>, { type: 'server', message: msg })
            mapped = true
          }
        }
        const banner = err.nonFieldErrors[0]
        if (banner) {
          toast.error(banner)
        } else if (!mapped) {
          toast.error(messages.receipts.createDialog.error)
        }
        return
      }
      toast.error(messages.receipts.createDialog.error)
    },
  })

  const onSubmit = handleSubmit((values) => {
    mutation.mutate({
      projectId,
      data: {
        title: values.title.trim(),
        document_number: values.document_number.trim(),
        notes: values.notes,
      },
    })
  })

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        if (mutation.isPending) return
        onOpenChange(next)
      }}
    >
      <DialogContent className="max-w-md" data-slot="receipt-create-dialog">
        <DialogHeader>
          <DialogTitle>{messages.receipts.createDialog.title}</DialogTitle>
          <DialogDescription>{messages.receipts.createDialog.description}</DialogDescription>
        </DialogHeader>

        <form className="space-y-4" onSubmit={onSubmit} noValidate>
          <div className="space-y-2">
            <Label htmlFor="receipt-create-title">
              {messages.receipts.createDialog.fields.title}
            </Label>
            <Input id="receipt-create-title" autoFocus autoComplete="off" {...register('title')} />
            {errors.title && (
              <p className="text-sm text-destructive" role="alert">
                {errors.title.message}
              </p>
            )}
          </div>

          <div className="space-y-2">
            <Label htmlFor="receipt-create-document-number">
              {messages.receipts.createDialog.fields.documentNumber}
            </Label>
            <Input
              id="receipt-create-document-number"
              autoComplete="off"
              {...register('document_number')}
            />
            {errors.document_number && (
              <p className="text-sm text-destructive" role="alert">
                {errors.document_number.message}
              </p>
            )}
          </div>

          <div className="space-y-2">
            <Label htmlFor="receipt-create-notes">
              {messages.receipts.createDialog.fields.notes}
            </Label>
            <textarea
              id="receipt-create-notes"
              rows={3}
              className="flex w-full rounded-md border border-input bg-transparent px-3 py-2 text-sm shadow-xs outline-none transition-[color,box-shadow] focus-visible:border-ring focus-visible:ring-[3px] focus-visible:ring-ring/50 disabled:cursor-not-allowed disabled:opacity-50"
              {...register('notes')}
            />
            {errors.notes && (
              <p className="text-sm text-destructive" role="alert">
                {errors.notes.message}
              </p>
            )}
          </div>

          <DialogFooter>
            <Button
              type="button"
              variant="ghost"
              onClick={() => onOpenChange(false)}
              disabled={mutation.isPending}
            >
              {messages.common.cancel}
            </Button>
            <Button type="submit" disabled={mutation.isPending}>
              {mutation.isPending ? (
                <>
                  <Loader2 className="mr-1 size-4 animate-spin" />
                  {messages.receipts.createDialog.pending}
                </>
              ) : (
                messages.receipts.createDialog.submit
              )}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
