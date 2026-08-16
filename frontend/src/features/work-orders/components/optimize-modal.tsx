import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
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
import {
  type OptimizeParamsInput,
  type OptimizeParamsOutput,
  optimizeParamsSchema,
} from '@/features/work-orders/schemas/optimize-params.schema'
import { messages } from '@/lib/i18n/messages'
import { zodResolver } from '@hookform/resolvers/zod'
import { Loader2 } from 'lucide-react'
import { useEffect } from 'react'
import { Controller, useForm } from 'react-hook-form'

import { type CurrentOptimizerParams, useOptimizeWorkOrder } from '../hooks/use-optimize-wo'

/**
 * OptimizeModal (W4-B12, T4.7).
 *
 * Two-stage flow:
 *
 *   `params` (form) → `running` (spinner) → close + toast (handled by hook).
 *
 * The original plan called for a `params → preview → confirm` sequence,
 * but the backend `POST /api/work-orders/{id}/optimize` endpoint commits
 * synchronously and returns `void` — there's no preview payload to show
 * before persistence. The deviation is tracked as `TBD-W4-Optimize` in
 * the architecture spec §10.
 *
 * Controlled-only: the parent owns `open` state. Cancel-on-overlay /
 * Escape is suppressed while pending so the user can't accidentally
 * dismiss the dialog mid-call (the optimize mutation finishes regardless,
 * but reopening then would show stale form values).
 *
 * `currentParams` mirrors the WO record (kerf is Decimal-as-string,
 * threshold is integer-mm, join-flag is nullable boolean). Defaults
 * collapse `null` to standard sane values: kerf 3 mm, threshold 500 mm,
 * join-from-two off.
 */
interface OptimizeModalProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  workOrderId: number
  woNumber: string
  currentParams: CurrentOptimizerParams
}

const DEFAULT_KERF_MM = 3
const DEFAULT_THRESHOLD_MM = 500

export function OptimizeModal({
  open,
  onOpenChange,
  workOrderId,
  woNumber,
  currentParams,
}: OptimizeModalProps) {
  const { trigger, isPending } = useOptimizeWorkOrder(workOrderId)

  const form = useForm<OptimizeParamsInput, unknown, OptimizeParamsOutput>({
    resolver: zodResolver(optimizeParamsSchema),
    defaultValues: {
      kerf_mm: currentParams.kerf_mm == null ? DEFAULT_KERF_MM : Number(currentParams.kerf_mm),
      remnant_threshold_mm: currentParams.remnant_threshold_mm ?? DEFAULT_THRESHOLD_MM,
      allow_join_from_two: currentParams.allow_join_from_two ?? false,
    },
  })

  // Re-sync the form when the parent re-opens with a new WO or when the
  // currentParams snapshot changes (e.g. another tab edited the WO).
  // Re-using the same modal instance across WOs without a key prop would
  // otherwise leak the previous form state.
  // biome-ignore lint/correctness/useExhaustiveDependencies: stable form ref + intentional reset on open transition only
  useEffect(() => {
    if (open) {
      form.reset({
        kerf_mm: currentParams.kerf_mm == null ? DEFAULT_KERF_MM : Number(currentParams.kerf_mm),
        remnant_threshold_mm: currentParams.remnant_threshold_mm ?? DEFAULT_THRESHOLD_MM,
        allow_join_from_two: currentParams.allow_join_from_two ?? false,
      })
    }
  }, [
    open,
    currentParams.kerf_mm,
    currentParams.remnant_threshold_mm,
    currentParams.allow_join_from_two,
  ])

  const onSubmit = form.handleSubmit(async (data) => {
    try {
      await trigger(data, currentParams)
      onOpenChange(false)
      form.reset()
    } catch {
      // Toast already surfaced by the hook; keep the modal mounted so
      // the user can review/correct values and retry without losing
      // their input.
    }
  })

  return (
    <Dialog
      open={open}
      onOpenChange={(next) => {
        // Suppress dismiss-while-pending — the underlying mutation can't
        // be cancelled, and unmounting the dialog would orphan the form
        // mid-submit.
        if (isPending) return
        onOpenChange(next)
      }}
    >
      <DialogContent
        className="max-w-md border-border-light bg-card/90 backdrop-blur-md"
        data-slot="optimize-modal"
      >
        <DialogHeader>
          <DialogTitle>{messages.optimize.title}</DialogTitle>
          <DialogDescription>
            {messages.optimize.description}
            {' · '}
            <span className="font-mono">{woNumber}</span>
          </DialogDescription>
        </DialogHeader>

        {isPending ? (
          <output
            className="flex items-center justify-center gap-2 py-8 text-muted-foreground"
            data-slot="optimize-running"
            aria-live="polite"
          >
            <Loader2 className="size-5 animate-spin" aria-hidden="true" />
            <span>{messages.optimize.running}</span>
          </output>
        ) : (
          <form onSubmit={onSubmit} className="space-y-4" noValidate>
            {/* Kerf */}
            <div className="space-y-1.5">
              <Label htmlFor="optimize-kerf">{messages.optimize.fields.kerf}</Label>
              <Input
                id="optimize-kerf"
                type="number"
                inputMode="decimal"
                step="0.1"
                min={0}
                max={50}
                {...form.register('kerf_mm')}
              />
              <p className="text-xs text-muted-foreground">{messages.optimize.fields.kerfHint}</p>
              {form.formState.errors.kerf_mm && (
                <p className="text-sm text-destructive" role="alert">
                  {form.formState.errors.kerf_mm.message}
                </p>
              )}
            </div>

            {/* Threshold */}
            <div className="space-y-1.5">
              <Label htmlFor="optimize-threshold">{messages.optimize.fields.threshold}</Label>
              <Input
                id="optimize-threshold"
                type="number"
                inputMode="numeric"
                step="1"
                min={0}
                max={10000}
                {...form.register('remnant_threshold_mm')}
              />
              <p className="text-xs text-muted-foreground">
                {messages.optimize.fields.thresholdHint}
              </p>
              {form.formState.errors.remnant_threshold_mm && (
                <p className="text-sm text-destructive" role="alert">
                  {form.formState.errors.remnant_threshold_mm.message}
                </p>
              )}
            </div>

            {/* Allow join from two — Radix Checkbox emits onCheckedChange,
                so RHF needs Controller (register would silently no-op). */}
            <Controller
              control={form.control}
              name="allow_join_from_two"
              render={({ field }) => (
                <div className="flex items-start gap-2">
                  <Checkbox
                    id="optimize-allow-join"
                    checked={field.value === true}
                    onCheckedChange={(checked) => field.onChange(checked === true)}
                    onBlur={field.onBlur}
                  />
                  <Label htmlFor="optimize-allow-join" className="cursor-pointer leading-snug">
                    {messages.optimize.fields.allowJoin}
                  </Label>
                </div>
              )}
            />

            <DialogFooter>
              <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
                {messages.common.cancel}
              </Button>
              <Button type="submit">{messages.optimize.run}</Button>
            </DialogFooter>
          </form>
        )}
      </DialogContent>
    </Dialog>
  )
}
