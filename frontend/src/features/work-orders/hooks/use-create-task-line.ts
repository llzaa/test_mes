import { formatApiError } from '@/lib/api/error'
import {
  getAppsWorkordersApiListTaskLinesQueryKey,
  useAppsWorkordersApiCreateTaskLine,
} from '@/lib/api/generated/endpoints'
import { messages } from '@/lib/i18n/messages'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

/**
 * Add a task line to a Work Order.
 *
 * Backend: `POST /api/work-orders/{wo_id}/task-lines` with `TaskLineCreate`.
 * Mutation arg shape (orval): `{workOrderId: number, data: TaskLineCreate}`.
 *
 * Invalidates only the task-lines list for the given `workOrderId` — adding a
 * task line doesn't affect status / issue lines, so we keep
 * the invalidation surface narrow. Toast is centralised here so every
 * call site (currently only the inline TaskAddRow) shows identical
 * feedback.
 */
export function useCreateTaskLine(workOrderId: number) {
  const qc = useQueryClient()
  return useAppsWorkordersApiCreateTaskLine({
    mutation: {
      onSuccess: () => {
        const target = getAppsWorkordersApiListTaskLinesQueryKey(workOrderId)
        qc.invalidateQueries({
          predicate: (q) => Array.isArray(q.queryKey) && q.queryKey[0] === target[0],
        })
        toast.success(messages.workOrders.taskAdd.created)
      },
      onError: (err) => toast.error(formatApiError(err)),
    },
  })
}
