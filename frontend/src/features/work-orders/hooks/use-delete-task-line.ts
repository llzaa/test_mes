import { formatApiError } from '@/lib/api/error'
import {
  getAppsWorkordersApiListTaskLinesQueryKey,
  useAppsWorkordersApiDeleteTaskLine,
} from '@/lib/api/generated/endpoints'
import { messages } from '@/lib/i18n/messages'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

/**
 * Delete a task line from a Work Order (only allowed in `draft`).
 *
 * Backend: `DELETE /api/task-lines/{line_id}` → 204.
 * Mutation arg shape (orval): `{lineId: number}`.
 *
 * Invalidates only the task-lines list — same narrow surface as the
 * create hook, since deletion doesn't affect status / issue lines.
 */
export function useDeleteTaskLine(workOrderId: number) {
  const qc = useQueryClient()
  return useAppsWorkordersApiDeleteTaskLine({
    mutation: {
      onSuccess: () => {
        const target = getAppsWorkordersApiListTaskLinesQueryKey(workOrderId)
        qc.invalidateQueries({
          predicate: (q) => Array.isArray(q.queryKey) && q.queryKey[0] === target[0],
        })
        toast.success(messages.workOrders.taskAdd.deleted)
      },
      onError: (err) => toast.error(formatApiError(err)),
    },
  })
}
