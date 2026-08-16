import { fetchStockMovements } from '@/features/reports/api'
import type { StockMovementsFilter } from '@/features/reports/schemas'
import { queryOptions } from '@tanstack/react-query'

/**
 * Stock-movements report query. Filter-dependent: the key changes whenever the
 * user edits a date / warehouse / project / group / preset, so the page reads
 * it through `useKeepPreviousQuery` (keep-previous-data) to avoid a Suspense
 * fallback flash on every change. `view` is intentionally NOT part of the key —
 * the three views are a client-side reshaping of the same fetched rows.
 */
export function stockMovementsReportQuery(filter: StockMovementsFilter) {
  return queryOptions({
    queryKey: ['stock-movements', filter],
    queryFn: () => fetchStockMovements(filter),
  })
}
