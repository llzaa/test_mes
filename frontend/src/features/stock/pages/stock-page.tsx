import { PageHeader } from '@/components/layout/page-header'
import { Skeleton } from '@/components/ui/skeleton'
import { messages } from '@/lib/i18n/messages'
import { useKeepPreviousQuery } from '@/lib/query/use-keep-previous-query'
import { cn } from '@/lib/utils'
import { Route } from '@/routes/_app/stock'
import { Suspense, useState } from 'react'
import { KpiRow } from '../components/kpi-row'
import { StockEmpty } from '../components/stock-empty'
import { type PageSize, StockPagination } from '../components/stock-pagination'
import { StockRowExpand } from '../components/stock-row-expand'
import { StockSearch } from '../components/stock-search'
import { type SortBy, type SortDir, StockTable } from '../components/stock-table'
import { TypeFilter } from '../components/type-filter'
import { WarehouseStrip } from '../components/warehouse-strip'
import { stockListQuery } from '../queries/stock-list-query'
import type { StockItemType } from '../types'

// Stable keys for the cold-load skeleton rows (static list → no index keys).
const STOCK_SKELETON_ROWS = ['s1', 's2', 's3', 's4', 's5', 's6', 's7', 's8', 's9', 's10']

export function StockPage() {
  return (
    <>
      <PageHeader title={messages.stock.title} subtitle={messages.stock.subtitle} />
      <Suspense fallback={<div>{messages.common.loading}</div>}>
        <StockPageContent />
      </Suspense>
    </>
  )
}

function StockPageContent() {
  const search = Route.useSearch()
  const navigate = Route.useNavigate()
  const [expandedKey, setExpandedKey] = useState<string | null>(null)

  const pageSize = search.page_size
  const offset = (search.page - 1) * pageSize
  const { data, isPlaceholderData } = useKeepPreviousQuery(
    stockListQuery({
      warehouse_ids: search.warehouse_ids.length ? search.warehouse_ids : undefined,
      item_types: search.item_types.length ? search.item_types : undefined,
      search: search.search || undefined,
      limit: pageSize,
      offset,
      sort_by: search.sort_by,
      sort_dir: search.sort_dir,
    }),
  )

  // First load (cold cache): body-local skeleton — the page-level <Suspense>
  // above no longer fires for this query (useQuery doesn't suspend).
  if (!data) return <StockListSkeleton />

  const setWarehouseIds = (ids: number[]) =>
    navigate({ search: (p) => ({ ...p, warehouse_ids: ids, page: 1 }) })
  const setItemTypes = (types: StockItemType[]) =>
    navigate({ search: (p) => ({ ...p, item_types: types, page: 1 }) })
  const setSearchText = (s: string) => navigate({ search: (p) => ({ ...p, search: s, page: 1 }) })
  const setSort = (next: { sort_by: SortBy; sort_dir: SortDir }) =>
    navigate({ search: (p) => ({ ...p, sort_by: next.sort_by, sort_dir: next.sort_dir, page: 1 }) })

  const setPage = (next: number) => navigate({ search: (p) => ({ ...p, page: next }) })
  const setPageSize = (next: PageSize) =>
    navigate({ search: (p) => ({ ...p, page_size: next, page: 1 }) })

  const resetFilters = () =>
    navigate({
      search: (p) => ({
        ...p,
        warehouse_ids: [],
        item_types: [],
        search: '',
        page: 1,
      }),
    })

  const filtersActive =
    search.warehouse_ids.length > 0 || search.item_types.length > 0 || !!search.search

  const singleWarehouse =
    search.warehouse_ids.length === 1
      ? data.warehouse_totals.find((t) => t.warehouse_id === search.warehouse_ids[0])
      : undefined

  const emptyVariant: 'all' | 'filtered' | 'warehouse' = !filtersActive
    ? 'all'
    : singleWarehouse
      ? 'warehouse'
      : 'filtered'

  return (
    <div className="flex flex-col gap-4">
      <KpiRow summary={data.summary} />
      <WarehouseStrip
        totals={data.warehouse_totals}
        selected={search.warehouse_ids}
        onChange={setWarehouseIds}
      />
      <div className="flex items-center gap-4">
        <TypeFilter
          selected={search.item_types}
          onChange={setItemTypes}
          totals={data.type_totals}
        />
        <StockSearch value={search.search} onChange={setSearchText} />
      </div>
      {/* keep-previous-data: results dim while a new filter fetches; filter
          controls above stay interactive (not wrapped). */}
      <div className={cn(isPlaceholderData && 'pointer-events-none opacity-60 transition-opacity')}>
        {data.items.length === 0 ? (
          <StockEmpty
            variant={emptyVariant}
            warehouseCode={singleWarehouse?.warehouse_code}
            onResetFilters={filtersActive ? resetFilters : undefined}
          />
        ) : (
          <div className="flex flex-col gap-4">
            <StockTable
              items={data.items}
              expandedKey={expandedKey}
              onRowExpand={(k) => setExpandedKey(k === expandedKey ? null : k)}
              renderExpand={(k) => <StockRowExpand stockKey={k} />}
              sortBy={search.sort_by}
              sortDir={search.sort_dir}
              onSortChange={setSort}
            />
            <StockPagination
              page={search.page}
              pageSize={pageSize}
              total={data.total}
              onPageChange={setPage}
              onPageSizeChange={setPageSize}
            />
          </div>
        )}
      </div>
    </div>
  )
}

/** First-load placeholder (cold cache) — body-local so the Shell never blanks. */
function StockListSkeleton() {
  return (
    <div className="flex flex-col gap-4">
      <Skeleton className="h-16 w-full" />
      <Skeleton className="h-10 w-full" />
      <div className="space-y-2">
        {STOCK_SKELETON_ROWS.map((k) => (
          <Skeleton key={k} className="h-9 w-full" />
        ))}
      </div>
    </div>
  )
}
