import {
  appsWorkordersApiDeletePreflight,
  getAppsWorkordersApiDeletePreflightQueryKey,
} from '@/lib/api/generated/endpoints'
import type { DeletePreflightOut } from '@/lib/api/generated/types.ts/deletePreflightOut'
import { queryOptions } from '@tanstack/react-query'

/**
 * Read-only "can-this-WO-be-deleted" query, fired only when the delete
 * dialog opens for a `draft` WO. Backend verifies the WO is у `draft` і
 * не має активних залежностей, returning:
 *
 *   - `can_delete: false` + `blockers[]` — UI surfaces a destructive banner
 *     and disables the confirm button.
 *   - `can_delete: true` — UI shows nothing extra and lets the user proceed.
 *
 * `staleTime: 0` because blockers can change between the moment the dialog
 * opens and the moment another tab posts a subordinate document; we want
 * a fresh check on every open. The query is keyed on the orval-generated
 * URL with the trailing slash preserved (the backend serves the route at
 * `/api/work-orders/{id}/delete-preflight/`).
 */
export const deletePreflightQuery = (workOrderId: number) =>
  queryOptions({
    queryKey: getAppsWorkordersApiDeletePreflightQueryKey(workOrderId),
    queryFn: async ({ signal }) =>
      (await appsWorkordersApiDeletePreflight(workOrderId, {
        signal,
      })) as unknown as DeletePreflightOut,
    staleTime: 0,
  })
