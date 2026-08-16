import type { QueryClient } from '@tanstack/react-query'

/**
 * Invalidate every TanStack-Query cache entry that belongs to a single
 * Work-Order's detail tree.
 *
 * **Why a helper, not an inline predicate?** Naïve `startsWith` on
 * `/api/work-orders/${workOrderId}` cross-matches IDs by prefix —
 * `/api/work-orders/1` would match `/api/work-orders/10`,
 * `/api/work-orders/11`, etc. We require either an exact match or a
 * trailing `/` (the URL boundary for sub-resources like
 * `/api/work-orders/1/output-lines/...`).
 *
 * Used by every line-update mutation hook (8 hooks total) so the
 * matching rule lives in one file.
 */
export function invalidateWorkOrderDetail(qc: QueryClient, workOrderId: number): void {
  const prefix = `/api/work-orders/${workOrderId}`
  qc.invalidateQueries({
    predicate: (q) => {
      const k = q.queryKey[0]
      if (typeof k !== 'string') return false
      return k === prefix || k.startsWith(`${prefix}/`)
    },
  })
}
