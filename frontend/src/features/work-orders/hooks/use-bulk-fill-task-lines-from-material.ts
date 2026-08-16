import { formatApiError } from '@/lib/api/error'
import {
  getAppsWorkordersApiListTaskLinesQueryKey,
  useAppsWorkordersApiBulkCreateTaskLinesFromMaterial,
} from '@/lib/api/generated/endpoints'
import type { TaskLineBulkFromMaterialOut } from '@/lib/api/generated/types.ts/taskLineBulkFromMaterialOut'
import { messages } from '@/lib/i18n/messages'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

/**
 * Bulk-create task lines from a material's deficit parts.
 *
 * Backend: POST /api/work-orders/{wo_id}/task-lines/bulk-from-material
 * Frontend is source-of-truth for which parts + qty to insert (computed from
 * deficits + skip-existing). Backend validates material/project membership and
 * skips Parts already on this WO; response `skipped_part_ids` tells which were
 * filtered server-side (defence-in-depth for stale UI).
 */
export function useBulkFillTaskLinesFromMaterial(workOrderId: number) {
  const qc = useQueryClient()
  return useAppsWorkordersApiBulkCreateTaskLinesFromMaterial({
    mutation: {
      onSuccess: (resp: unknown) => {
        const target = getAppsWorkordersApiListTaskLinesQueryKey(workOrderId)
        qc.invalidateQueries({
          predicate: (q) => Array.isArray(q.queryKey) && q.queryKey[0] === target[0],
        })
        const body = resp as TaskLineBulkFromMaterialOut
        const added = body.created.length
        const skipped = body.skipped_part_ids.length
        const m = messages.workOrders.materialAutoFill.result
        toast.success(skipped > 0 ? m.addedAndSkipped(added, skipped) : m.addedOnly(added))
      },
      onError: (err) => toast.error(formatApiError(err)),
    },
  })
}
