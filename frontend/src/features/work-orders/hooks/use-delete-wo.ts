import { formatApiError } from '@/lib/api/error'
import { useAppsWorkordersApiDeleteWorkOrder } from '@/lib/api/generated/endpoints'
import { messages } from '@/lib/i18n/messages'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

/**
 * Mutation hook for `DELETE /api/work-orders/{id}` — hard delete (DRAFT only).
 *
 * ADR-0004: WO is two-state (`draft ⇄ posted`), and the only way "off" the
 * lifecycle is hard delete from `draft`. Backend gates це через
 * `delete-preflight` check (див. `delete-preflight-query.ts`); 409 з'являється
 * якщо документ не у `draft` або має активні залежності — `formatApiError`
 * прокидає `blockers[]` повідомлення у toast.
 *
 * Caller responsibilities (Task 8):
 *   - run `deletePreflightQuery` first, disable confirm-button if blocked
 *   - navigate away from `/work-orders/{id}` after success (this hook only
 *     invalidates caches; nav stays in component layer)
 */
export function useDeleteWorkOrder() {
  const qc = useQueryClient()
  return useAppsWorkordersApiDeleteWorkOrder({
    mutation: {
      onSuccess: () => {
        qc.invalidateQueries({
          predicate: (q) =>
            Array.isArray(q.queryKey) &&
            typeof q.queryKey[0] === 'string' &&
            q.queryKey[0].startsWith('/api/work-orders'),
        })
        toast.success(messages.workOrders.transitions.deleted)
      },
      onError: (err) => {
        toast.error(formatApiError(err))
      },
    },
  })
}
