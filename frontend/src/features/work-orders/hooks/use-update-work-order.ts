import { invalidateWorkOrderDetail } from '@/features/work-orders/utils/invalidate-wo-detail'
import { formatApiError } from '@/lib/api/error'
import { useAppsWorkordersApiUpdateWorkOrder } from '@/lib/api/generated/endpoints'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

/**
 * Mutation hook for the WO Detail header card's inline edits.
 *
 * Backend: `PUT /api/work-orders/{wo_id}` with `WorkOrderUpdate` (every
 * field optional + nullable — see `workOrderUpdate.ts`). The header card
 * commits a **single field** per blur, so the consumer pre-shapes the
 * `data` payload to one key.
 *
 * Invalidates the entire WO detail prefix (same predicate the line hooks
 * use) so any header-derived UI elsewhere on the page resyncs.
 */
export function useUpdateWorkOrder(workOrderId: number) {
  const qc = useQueryClient()
  return useAppsWorkordersApiUpdateWorkOrder({
    mutation: {
      onSuccess: () => {
        invalidateWorkOrderDetail(qc, workOrderId)
      },
      onError: (err) => {
        toast.error(formatApiError(err))
      },
    },
  })
}
