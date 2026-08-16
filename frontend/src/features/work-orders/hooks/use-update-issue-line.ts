import { invalidateWorkOrderDetail } from '@/features/work-orders/utils/invalidate-wo-detail'
import { formatApiError } from '@/lib/api/error'
import { useAppsWorkordersApiUpdateIssueLine } from '@/lib/api/generated/endpoints'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

/**
 * Inline-edit hook for **planned** quantity / notes on an IssueLine.
 *
 * Editable only when the WO is in `draft` (see `canEditPlannedQty`).
 * Invalidates every cache entry under the WO detail key prefix so the
 * detail page re-renders with the persisted server-side state. Errors
 * surface via a sonner toast — the InlineCell handles its own optimistic
 * rollback.
 *
 * Backend: `PATCH /api/issue-lines/{lineId}` with `IssueLineUpdate`.
 */
export function useUpdateIssueLine(workOrderId: number) {
  const qc = useQueryClient()
  return useAppsWorkordersApiUpdateIssueLine({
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
