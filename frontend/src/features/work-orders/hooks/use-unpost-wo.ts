import { invalidateWorkOrderDetail } from '@/features/work-orders/utils/invalidate-wo-detail'
import { formatApiError } from '@/lib/api/error'
import { useAppsWorkordersApiUnpostWorkOrderEndpoint } from '@/lib/api/generated/endpoints'
import { messages } from '@/lib/i18n/messages'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

/**
 * Mutation hook for `POST /api/work-orders/{id}/unpost` — `posted → draft`.
 *
 * ADR-0004: WO is two-state (`draft ⇄ posted`); `unpost` is the universal
 * reversal that brings the document back to `draft` for editing. WO itself
 * has no stock effects (those live in MIN/GR/PR/SR), so unpost just flips
 * status + clears `posted_at`.
 *
 * Backend 409 guards (відображаються через `formatApiError` → toast):
 *   - проведені subordinate documents (MIN/GR/PR) → "спочатку розпровести"
 *   - інші перевірки інваріантів стану
 */
export function useUnpostWorkOrder(workOrderId: number) {
  const qc = useQueryClient()
  return useAppsWorkordersApiUnpostWorkOrderEndpoint({
    mutation: {
      onSuccess: () => {
        invalidateWorkOrderDetail(qc, workOrderId)
        qc.invalidateQueries({
          predicate: (q) =>
            Array.isArray(q.queryKey) &&
            typeof q.queryKey[0] === 'string' &&
            q.queryKey[0].startsWith('/api/work-orders'),
        })
        toast.success(messages.workOrders.transitions.unposted)
      },
      onError: (err) => {
        toast.error(formatApiError(err))
      },
    },
  })
}
