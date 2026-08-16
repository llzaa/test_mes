import { invalidateWorkOrderDetail } from '@/features/work-orders/utils/invalidate-wo-detail'
import { formatApiError } from '@/lib/api/error'
import { useAppsWorkordersApiReplaceCutPlanEndpoint } from '@/lib/api/generated/endpoints'
import { messages } from '@/lib/i18n/messages'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

import type { CutPlanReplaceOutput } from '../schemas/cut-plan-replace.schema'

/**
 * Mutation hook для atomic cut-plan replace.
 *
 * Wraps `appsWorkordersApiReplaceCutPlanEndpoint` and:
 *  1. Invalidates WO-detail cache (cut-plan-lines + placements + task-lines
 *     + issue-lines + output-lines + WO body) on success.
 *  2. Surfaces success/failure toast.
 *
 * Field-level errors (HTTP 400 з `{errors: {lines: [...]}}`) лишаються у
 * `mutation.error` — компонент розпакує їх у `setInlineErrors` поверх барів.
 */
export function useReplaceCutPlan(workOrderId: number) {
  const qc = useQueryClient()
  const mutation = useAppsWorkordersApiReplaceCutPlanEndpoint({
    mutation: {
      onSuccess: () => {
        invalidateWorkOrderDetail(qc, workOrderId)
        toast.success(messages.cutPlan.editor.toasts.success)
      },
      onError: (err) => {
        toast.error(`${messages.cutPlan.editor.toasts.failed}: ${formatApiError(err)}`)
      },
    },
  })

  const trigger = (payload: CutPlanReplaceOutput) =>
    mutation.mutateAsync({ workOrderId, data: payload })

  return {
    trigger,
    isPending: mutation.isPending,
    error: mutation.error,
  }
}
