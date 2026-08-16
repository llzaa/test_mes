import { invalidateWorkOrderDetail } from '@/features/work-orders/utils/invalidate-wo-detail'
import { formatApiError } from '@/lib/api/error'
import { useAppsWorkordersApiUpdateOutputLine } from '@/lib/api/generated/endpoints'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

/**
 * Inline-edit hook for **planned** fields on an OutputLine.
 *
 * Editable only when the WO is in `draft`. Invalidates the WO detail
 * cache prefix so the detail page reflects server-side state.
 *
 * Backend: `PATCH /api/output-lines/{lineId}` with `OutputLineUpdate`.
 */
export function useUpdateOutputLine(workOrderId: number) {
  const qc = useQueryClient()
  return useAppsWorkordersApiUpdateOutputLine({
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
