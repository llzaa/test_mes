import { useAppsWorkordersApiCreateWorkOrder } from '@/lib/api/generated/endpoints'
import type { WorkOrderOut } from '@/lib/api/generated/types.ts/workOrderOut'
import { useQueryClient } from '@tanstack/react-query'

/**
 * Thin TanStack-Query mutation wrapper around the orval-generated
 * `useAppsWorkordersApiCreateWorkOrder` hook, with two domain-specific
 * additions:
 *
 *  1. Invalidates the WO list cache on success so the new draft shows
 *     up the moment the user lands on the redirected detail page (and
 *     any other open list view across the app). Invalidation matches
 *     **all** orval-generated WO-list query variants by URL prefix —
 *     orval's keys start with the request URL (`/api/work-orders`),
 *     not the symbolic `['workOrders']` namespace from `queryKeys`.
 *  2. Casts the response body — orval's generator types it as the
 *     enveloped `{data, status, headers}` shape, but `customFetch`
 *     returns the bare body, so consumers downstream want a plain
 *     `WorkOrderOut`.
 *
 * **Navigation is intentionally NOT done here.** The popover passes
 * `onSuccess` itself (so it can also close the dialog and run
 * `form.reset`) — keeping the hook pure means component tests don't
 * need a router context. This mirrors the W2 "service vs UI"
 * split: hook = data, component = side-effects.
 */
interface UseCreateWorkOrderOptions {
  onSuccess?: (wo: WorkOrderOut) => void
  onError?: (err: unknown) => void
}

export function useCreateWorkOrder(options: UseCreateWorkOrderOptions = {}) {
  const qc = useQueryClient()
  return useAppsWorkordersApiCreateWorkOrder({
    mutation: {
      onSuccess: (response) => {
        // customFetch returns the bare body; orval's TS envelope is a generator artefact.
        const wo = response as unknown as WorkOrderOut
        qc.invalidateQueries({
          // Orval keys: `[ '/api/work-orders', params? ]`. Prefix-match by predicate
          // so every paginated/filtered variant in cache is invalidated at once.
          predicate: (q) =>
            Array.isArray(q.queryKey) &&
            typeof q.queryKey[0] === 'string' &&
            q.queryKey[0].startsWith('/api/work-orders'),
        })
        options.onSuccess?.(wo)
      },
      onError: (err) => {
        options.onError?.(err)
      },
    },
  })
}
