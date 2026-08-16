import {
  appsWorkordersApiListOperations,
  getAppsWorkordersApiListOperationsQueryKey,
} from '@/lib/api/generated/endpoints'
import type { OperationOut } from '@/lib/api/generated/types.ts/operationOut'
import { queryOptions } from '@tanstack/react-query'

/**
 * Operation catalog — small, near-static list (`{code, name, work_order_types[]}`).
 * Cached aggressively (5 min) since admin rarely toggles it; consumers filter
 * by `op.is_active && op.work_order_types.includes(woType)` at the call site
 * (e.g. the inline TaskAddRow shows only operations compatible with the WO's
 * type).
 */
export const operationsQuery = () =>
  queryOptions({
    queryKey: getAppsWorkordersApiListOperationsQueryKey(),
    queryFn: async ({ signal }) =>
      (await appsWorkordersApiListOperations(undefined, {
        signal,
      })) as unknown as readonly OperationOut[],
    staleTime: 5 * 60_000,
  })
