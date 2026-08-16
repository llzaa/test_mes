import { customFetch } from '@/lib/api/fetcher'
import { queryOptions } from '@tanstack/react-query'
import type { StockOriginsResponse } from '../types'

export function stockOriginsQuery(key: string) {
  return queryOptions({
    queryKey: ['stock', 'origins', key],
    queryFn: async (): Promise<StockOriginsResponse> => {
      const res = await customFetch<StockOriginsResponse>(
        `/api/stock/origins?key=${encodeURIComponent(key)}`
      )
      return res
    },
    enabled: !!key,
  })
}
