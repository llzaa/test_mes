import { customFetch } from '@/lib/api/fetcher'

import {
  type StockMovementsFilter,
  type StockMovementsReportOut,
  StockMovementsReportOutSchema,
} from './schemas'

export async function fetchStockMovements(
  filter: StockMovementsFilter,
): Promise<StockMovementsReportOut> {
  const params = new URLSearchParams()
  params.set('period_from', filter.period_from)
  params.set('period_to', filter.period_to)
  params.set('preset', filter.preset)

  const lists: Array<[string, number[] | string[] | null | undefined]> = [
    ['project_ids', filter.project_ids],
    ['warehouse_ids', filter.warehouse_ids],
    ['item_kinds', filter.item_kinds],
    ['group_ids', filter.group_ids],
  ]
  for (const [key, values] of lists) {
    if (!values) continue
    for (const item of values) params.append(key, String(item))
  }

  const data = await customFetch<unknown>(`/api/reports/stock-movements?${params}`)
  return StockMovementsReportOutSchema.parse(data)
}
