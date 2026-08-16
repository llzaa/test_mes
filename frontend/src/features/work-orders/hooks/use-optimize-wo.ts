import { invalidateWorkOrderDetail } from '@/features/work-orders/utils/invalidate-wo-detail'
import { formatApiError } from '@/lib/api/error'
import {
  useAppsWorkordersApiOptimizeWorkOrderEndpoint,
  useAppsWorkordersApiUpdateWorkOrder,
} from '@/lib/api/generated/endpoints'
import { messages } from '@/lib/i18n/messages'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

import type { OptimizeParamsOutput } from '../schemas/optimize-params.schema'

/**
 * Read the WO's three optimizer-tunable fields. The shape mirrors what
 * `OptimizeModal` receives from the WO detail page, so we can sniff
 * "did the user change anything?" without a deeper diff. `kerf_mm` is a
 * Decimal-as-string on the wire (`WorkOrderOut.kerf_mm: string | null`);
 * the form stores it as `number | null`. We compare on the numeric form,
 * so `'3' === 3` is treated as "no change".
 */
export interface CurrentOptimizerParams {
  kerf_mm: string | number | null
  remnant_threshold_mm: number | null
  allow_join_from_two: boolean | null
}

/**
 * Two-mutation aggregate hook for the OptimizeModal flow (W4-B12, T4.7).
 *
 * The optimize endpoint reads optimizer parameters from the WO itself, so
 * the modal persists any edits via `PUT /api/work-orders/{id}` *before*
 * posting `POST /api/work-orders/{id}/optimize`. Both calls run via the
 * orval-generated mutation hooks; this wrapper:
 *
 *  1. Skips the PUT entirely if the user didn't actually change a value
 *     (by-numeric comparison; see `paramsChanged`).
 *  2. Invalidates the WO-detail cache prefix on optimize success so
 *     `cut-plan-lines` and the WO body reload with the new placements.
 *  3. Surfaces a single toast on success/failure (the modal stays
 *     UI-only for any field-level error mapping if it comes up later).
 *
 * The hook intentionally exposes a flat `trigger(params, currentValues)`
 * instead of a `mutate` — the two underlying mutations are an
 * implementation detail, and the modal only cares about a single
 * combined `isPending`.
 */
export function useOptimizeWorkOrder(workOrderId: number) {
  const qc = useQueryClient()

  const updateMutation = useAppsWorkordersApiUpdateWorkOrder()

  const optimizeMutation = useAppsWorkordersApiOptimizeWorkOrderEndpoint({
    mutation: {
      onSuccess: () => {
        invalidateWorkOrderDetail(qc, workOrderId)
        toast.success(messages.optimize.toasts.success)
      },
      onError: (err) => {
        toast.error(`${messages.optimize.toasts.failed}: ${formatApiError(err)}`)
      },
    },
  })

  const trigger = async (
    params: OptimizeParamsOutput,
    currentValues: CurrentOptimizerParams,
  ): Promise<void> => {
    if (paramsChanged(params, currentValues)) {
      // Send only the optimizer-relevant subset; the backend
      // `WorkOrderUpdate` schema treats every other field as untouched
      // when omitted (`Optional[T] = None`), so there's no risk of
      // wiping out unrelated WO fields.
      await updateMutation.mutateAsync({
        workOrderId,
        data: {
          kerf_mm: params.kerf_mm,
          remnant_threshold_mm: params.remnant_threshold_mm,
          allow_join_from_two: params.allow_join_from_two,
        },
      })
    }
    await optimizeMutation.mutateAsync({ workOrderId })
  }

  return {
    trigger,
    isPending: updateMutation.isPending || optimizeMutation.isPending,
    isUpdating: updateMutation.isPending,
    isOptimizing: optimizeMutation.isPending,
  }
}

/**
 * Numeric-equivalent diff for the three optimizer fields.
 *
 * `kerf_mm` is a Decimal-as-string on the WO model (e.g. `'3.0'`); the
 * form holds a plain `number`. Comparing both sides via `Number(...)`
 * ('3.0' → 3, 3 → 3) collapses representation differences. `null` from
 * either side surfaces as `NaN`, which won't equal another number — so
 * `null vs number` is correctly treated as "changed".
 *
 * The boolean field is also nullable on the wire (`null` = unset);
 * direct equality is fine because the form's `Controller` always emits
 * a real boolean once the user touches the checkbox.
 */
function paramsChanged(next: OptimizeParamsOutput, current: CurrentOptimizerParams): boolean {
  const nextKerf = next.kerf_mm == null ? null : Number(next.kerf_mm)
  const currentKerf = current.kerf_mm == null ? null : Number(current.kerf_mm)
  if (nextKerf !== currentKerf) return true
  if (next.remnant_threshold_mm !== current.remnant_threshold_mm) return true
  if (next.allow_join_from_two !== current.allow_join_from_two) return true
  return false
}
