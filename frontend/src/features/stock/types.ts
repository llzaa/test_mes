export type StockItemType = 'material' | 'remnant' | 'part' | 'assembly'

export interface StockListItem {
  key: string
  item_type: StockItemType
  code: string
  name: string
  size_mm: number | null
  warehouse_id: number | null
  warehouse_code: string | null
  warehouse_name: string | null
  quantity: number
}

export interface WarehouseTotal {
  warehouse_id: number | null
  warehouse_code: string
  warehouse_name: string
  quantity: number
}

export interface StockTypeTotal {
  item_type: StockItemType
  quantity: number
  groups: number
}

export interface StockBiggestWarehouse {
  warehouse_id: number | null
  warehouse_code: string
  warehouse_name: string
  quantity: number
}

export interface StockSummary {
  total_quantity: number
  total_groups: number
  biggest_warehouse: StockBiggestWarehouse | null
  unique_codes: number
}

export interface StockListResponse {
  total: number
  items: StockListItem[]
  warehouse_totals: WarehouseTotal[]
  type_totals: StockTypeTotal[]
  summary: StockSummary
}

export interface StockOriginEntry {
  origin: 'work_order' | 'receipt' | 'adjustment'
  label: string
  ref_kind: 'work_order' | 'stock_receipt' | null
  ref_id: number | null
  quantity: number
  latest_at: string
}

export interface StockOriginsResponse {
  key: string
  origins: StockOriginEntry[]
}
