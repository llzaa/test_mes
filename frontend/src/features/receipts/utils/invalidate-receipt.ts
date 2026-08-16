import type { QueryClient } from '@tanstack/react-query'

/**
 * Invalidate every TanStack-Query cache entry that belongs to a single
 * Stock-Receipt's detail tree, plus the project-scoped list cache so the
 * receipts list page reflects status / line-count changes.
 *
 * **Why a helper, not an inline predicate?** Naive `startsWith` on
 * `/api/stock-receipts/${stockReceiptId}` cross-matches IDs by prefix —
 * `/api/stock-receipts/1` would match `/api/stock-receipts/10`,
 * `/api/stock-receipts/11`, etc. We require either an exact match or a
 * trailing `/` (the URL boundary for sub-resources like
 * `/api/stock-receipts/1/lines/...`).
 *
 * Mirrors `invalidateWorkOrderDetail` (work-orders side); kept feature-local
 * to avoid premature shared abstraction.
 */
export function invalidateReceipt(
  qc: QueryClient,
  stockReceiptId: number,
  projectId?: number,
): void {
  const prefix = `/api/stock-receipts/${stockReceiptId}`
  const inventoryPrefix = projectId != null && projectId > 0 ? `/api/projects/${projectId}` : null

  qc.invalidateQueries({
    predicate: (q) => {
      const k = q.queryKey[0]
      if (typeof k !== 'string') return false
      // Detail + sub-resources (lines).
      if (k === prefix || k.startsWith(`${prefix}/`)) return true
      // Global list (project filter lives in queryKey[1] as `{ project_id }`).
      // Invalidate any `/api/stock-receipts` list; only mounted queries refetch.
      if (k === '/api/stock-receipts') return true
      // Inventory lists for this project — post/unpost flips stock state, тому
      // `material-stock-items` і `stock-lots` мають перечитатись.
      if (inventoryPrefix) {
        if (
          k === `${inventoryPrefix}/material-stock-items` ||
          k === `${inventoryPrefix}/stock-lots`
        ) {
          return true
        }
      }
      return false
    },
  })
}
