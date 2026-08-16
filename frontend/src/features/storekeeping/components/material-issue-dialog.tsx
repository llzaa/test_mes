import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import { ApiError } from '@/lib/api/error'
import { messages } from '@/lib/i18n/messages'
import { zodResolver } from '@hookform/resolvers/zod'
import { type FieldPath, useFieldArray, useForm } from 'react-hook-form'
import { z } from 'zod'
import { useCreateMaterialIssue } from '../hooks/use-create-material-issue'

const intIdOrNull = z.coerce
  .number()
  .int()
  .positive()
  .nullable()
  .or(z.literal('').transform(() => null))

const lineSchema = z.object({
  material_stock_lot_id: intIdOrNull,
  material_stock_item_id: intIdOrNull,
  stock_item_id: intIdOrNull,
  qty_issued: z.coerce.number().int().positive(),
  lot_substituted: z.boolean().default(false),
  substitution_reason: z.string().default(''),
})

const schema = z.object({
  issue_date: z.string().min(1),
  recipient_id: z.coerce.number().int().positive(),
  lines: z.array(lineSchema).min(1),
})

type FormInput = z.input<typeof schema>
type FormOutput = z.output<typeof schema>

interface MaterialIssueDialogProps {
  workOrderId: number
  projectId: number
  onClose: () => void
}

/**
 * "Створити Накладну на видачу" modal.
 *
 *  - POSTs `MaterialIssueCreateIn` to the project-scoped material-issues
 *    endpoint (create + post in one act on the backend service).
 *  - 400 / 409 field errors are mapped back onto matching RHF fields;
 *    `non_field_errors` surface as a banner string below the form.
 *
 * Кожен рядок видачі має рівно один target — `material_stock_lot_id`
 * (raw сировина агрегатом), `material_stock_item_id` (обрізок), або
 * `stock_item_id` (готова деталь / вузол). Backend перевіряє exactly-one
 * і 409-ить при наявності > 1 заповнених.
 */
export function MaterialIssueDialog({ workOrderId, projectId, onClose }: MaterialIssueDialogProps) {
  const form = useForm<FormInput, unknown, FormOutput>({
    resolver: zodResolver(schema),
    defaultValues: {
      issue_date: new Date().toISOString().slice(0, 10),
      recipient_id: undefined,
      lines: [],
    },
  })

  const {
    register,
    handleSubmit,
    control,
    setError,
    formState: { errors, isSubmitting },
  } = form

  const { fields, append, remove } = useFieldArray({ control, name: 'lines' })

  const labels = messages.storekeeping.dialog

  const mutation = useCreateMaterialIssue(projectId, workOrderId)

  const onSubmit = handleSubmit((data) => {
    return mutation.mutateAsync(data).then(
      () => onClose(),
      (err: unknown) => {
        if (err instanceof ApiError) {
          for (const [field, list] of Object.entries(err.errors)) {
            const msg = list?.[0]
            if (!msg) continue
            setError(field as FieldPath<FormInput>, { type: 'server', message: msg })
          }
        }
      },
    )
  })

  const nonFieldError = mutation.error instanceof ApiError ? mutation.error.nonFieldErrors[0] : null

  return (
    <Dialog open onOpenChange={(open) => !open && onClose()}>
      <DialogContent className="max-w-3xl">
        <DialogHeader>
          <DialogTitle>{labels.title}</DialogTitle>
        </DialogHeader>

        <form onSubmit={onSubmit} className="space-y-4">
          <div className="grid grid-cols-2 gap-3">
            <div className="space-y-1">
              <Label htmlFor="issue_date">{labels.issueDate}</Label>
              <Input id="issue_date" type="date" {...register('issue_date')} />
              {errors.issue_date && (
                <p className="text-destructive text-xs">{errors.issue_date.message}</p>
              )}
            </div>
            <div className="space-y-1">
              <Label htmlFor="recipient_id">{labels.recipient}</Label>
              <Input
                id="recipient_id"
                type="number"
                inputMode="numeric"
                {...register('recipient_id')}
              />
              {errors.recipient_id && (
                <p className="text-destructive text-xs">{errors.recipient_id.message}</p>
              )}
            </div>
          </div>

          <div className="space-y-2">
            {fields.map((field, idx) => (
              <div key={field.id} className="grid grid-cols-[1fr_1fr_1fr_1fr_auto] gap-2 items-end">
                <div className="space-y-1">
                  <Label className="text-xs">MSL ID</Label>
                  <Input
                    type="number"
                    inputMode="numeric"
                    {...register(`lines.${idx}.material_stock_lot_id`)}
                  />
                </div>
                <div className="space-y-1">
                  <Label className="text-xs">MSI ID</Label>
                  <Input
                    type="number"
                    inputMode="numeric"
                    {...register(`lines.${idx}.material_stock_item_id`)}
                  />
                </div>
                <div className="space-y-1">
                  <Label className="text-xs">{labels.line.lot}</Label>
                  <Input
                    type="number"
                    inputMode="numeric"
                    {...register(`lines.${idx}.stock_item_id`)}
                  />
                </div>
                <div className="space-y-1">
                  <Label className="text-xs">{labels.line.qty}</Label>
                  <Input
                    type="number"
                    inputMode="numeric"
                    {...register(`lines.${idx}.qty_issued`)}
                  />
                </div>
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => remove(idx)}
                  aria-label={messages.common.delete}
                >
                  ×
                </Button>
              </div>
            ))}
            <Button
              type="button"
              variant="outline"
              size="sm"
              onClick={() =>
                append({
                  material_stock_lot_id: null,
                  material_stock_item_id: null,
                  stock_item_id: null,
                  qty_issued: 0,
                  lot_substituted: false,
                  substitution_reason: '',
                })
              }
            >
              {labels.addLine}
            </Button>
            {errors.lines?.message && (
              <p className="text-destructive text-xs">{errors.lines.message}</p>
            )}
          </div>

          {nonFieldError && (
            <p className="text-destructive text-sm" role="alert">
              {nonFieldError}
            </p>
          )}

          <DialogFooter>
            <Button type="button" variant="ghost" onClick={onClose}>
              {labels.cancel}
            </Button>
            <Button type="submit" disabled={isSubmitting || mutation.isPending}>
              {labels.submit}
            </Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  )
}
