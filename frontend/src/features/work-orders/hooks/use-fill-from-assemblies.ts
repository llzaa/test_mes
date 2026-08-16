import { formatApiError } from '@/lib/api/error'
import {
  getAppsWorkordersApiListIssueLinesQueryKey,
  getAppsWorkordersApiListTaskLinesQueryKey,
  useAppsWorkordersApiFillFromAssembliesEndpoint,
} from '@/lib/api/generated/endpoints'
import type { FillFromAssembliesOut } from '@/lib/api/generated/types.ts/fillFromAssembliesOut'
import { messages } from '@/lib/i18n/messages'
import { useQueryClient } from '@tanstack/react-query'
import { toast } from 'sonner'

/**
 * «Заповнити з вузлів» для наряду зварювальника (ADR-0007).
 *
 * Backend: POST /api/work-orders/{wo_id}/fill-from-assemblies — full-replace.
 * Frontend шле повний набір `(вузол, кількість)`; backend атомарно перебудовує
 * task lines (по 1 на вузол) + issue lines (деталі з BOM, згруповані по
 * спільних деталях). Інвалідовуємо обидві колекції — fill міняє і завдання,
 * і видачу.
 */
export function useFillFromAssemblies(workOrderId: number) {
  const qc = useQueryClient()
  return useAppsWorkordersApiFillFromAssembliesEndpoint({
    mutation: {
      onSuccess: (resp: unknown) => {
        const taskKey = getAppsWorkordersApiListTaskLinesQueryKey(workOrderId)
        const issueKey = getAppsWorkordersApiListIssueLinesQueryKey(workOrderId)
        qc.invalidateQueries({
          predicate: (q) =>
            Array.isArray(q.queryKey) &&
            (q.queryKey[0] === taskKey[0] || q.queryKey[0] === issueKey[0]),
        })
        const body = resp as FillFromAssembliesOut
        toast.success(
          messages.workOrders.assemblyAutoFill.result(
            body.task_lines.length,
            body.issue_lines.length,
          ),
        )
      },
      onError: (err) => toast.error(formatApiError(err)),
    },
  })
}
