import { invalidateWorkOrderDetail } from '@/features/work-orders/utils/invalidate-wo-detail'
import { formatApiError } from '@/lib/api/error'
import { useAppsWorkordersApiPostWorkOrderEndpoint } from '@/lib/api/generated/endpoints'
import { messages } from '@/lib/i18n/messages'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

/**
 * Mutation hook for `POST /api/work-orders/{id}/post` — `issued → posted`.
 *
 * ADR-0003: WO.post is validate-only + OutputLine snapshot — no stock
 * mutations (those happen via MIN/GR/PR). Invalidates the WO detail tree
 * (status + timestamps) and broader work-order caches.
 */
export function usePostWorkOrder(workOrderId: number) {
  const qc = useQueryClient()
  return useAppsWorkordersApiPostWorkOrderEndpoint({
    mutation: {
      onSuccess: () => {
        invalidateWorkOrderDetail(qc, workOrderId)
        qc.invalidateQueries({
          predicate: (q) =>
            Array.isArray(q.queryKey) &&
            typeof q.queryKey[0] === 'string' &&
            q.queryKey[0].startsWith('/api/work-orders'),
        })
        toast.success(messages.workOrders.transitions.posted)
      },
      onError: (err) => {
        toast.error(formatApiError(err))
      },
    },
  })
}
