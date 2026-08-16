import { customFetch } from '@/lib/api/fetcher'
import { queryOptions } from '@tanstack/react-query'
import type { StockListResponse, StockItemType } from '../types'

interface StockListParams {
  warehouse_ids?: number[]
  item_types?: StockItemType[]
  search?: string
  limit?: number
  offset?: number
  sort_by?: 'warehouse' | 'code' | 'name' | 'quantity' | 'size'
  sort_dir?: 'asc' | 'desc'
}

export function stockListQuery(params: StockListParams = {}) {
  return queryOptions({
    queryKey: ['stock', 'list', params],
    queryFn: async (): Promise<StockListResponse> => {
      const search = new URLSearchParams()
      params.warehouse_ids?.forEach((id) => search.append('warehouse_id', String(id)))
      params.item_types?.forEach((t) => search.append('item_type', t))
      if (params.search) search.set('search', params.search)
      search.set('limit', String(params.limit ?? 50))
      search.set('offset', String(params.offset ?? 0))
      if (params.sort_by) search.set('sort_by', params.sort_by)
      if (params.sort_dir) search.set('sort_dir', params.sort_dir)

      const res = await customFetch<StockListResponse>(`/api/stock?${search.toString()}`)
      return res
    },
  })
}
