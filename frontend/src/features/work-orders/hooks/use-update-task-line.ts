import { invalidateWorkOrderDetail } from '@/features/work-orders/utils/invalidate-wo-detail'
import { formatApiError } from '@/lib/api/error'
import { useAppsWorkordersApiUpdateTaskLine } from '@/lib/api/generated/endpoints'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

/**
 * Inline-edit hook for **planned** fields on a TaskLine.
 *
 * Editable only when the WO is in `draft`. Invalidates the WO detail
 * cache prefix so the detail page reflects server-side state.
 *
 * Backend: `PATCH /api/task-lines/{lineId}` with `TaskLineUpdate`.
 */
export function useUpdateTaskLine(workOrderId: number) {
  const qc = useQueryClient()
  return useAppsWorkordersApiUpdateTaskLine({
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
