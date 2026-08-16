import { useNavigate, useSearch } from '@tanstack/react-router'
import { useMemo } from 'react'

import { PageHeader } from '@/components/layout/page-header'
import { Skeleton } from '@/components/ui/skeleton'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { ReportFiltersPanel } from '@/features/reports/ReportFiltersPanel'
import { ReportTable } from '@/features/reports/ReportTable'
import type { ReportView } from '@/features/reports/lib/filter-rows'
import { filterRowsByView } from '@/features/reports/lib/filter-rows'
import { stockMovementsReportQuery } from '@/features/reports/queries/stock-movements-query'
import type { StockMovementsFilter } from '@/features/reports/schemas'
import { messages } from '@/lib/i18n/messages'
import { useKeepPreviousQuery } from '@/lib/query/use-keep-previous-query'
import { cn } from '@/lib/utils'

const VIEW_META: Record<ReportView, { title: string; subtitle: string; tab: string }> = {
  movements: {
    title: messages.reports.stockMovements.title,
    subtitle: messages.reports.stockMovements.description,
    tab: messages.reports.views.movements,
  },
  balances: {
    title: messages.reports.stockBalances.title,
    subtitle: messages.reports.stockBalances.description,
    tab: messages.reports.views.balances,
  },
  consumption: {
    title: messages.reports.materialConsumption.title,
    subtitle: messages.reports.materialConsumption.description,
    tab: messages.reports.views.consumption,
  },
}

const VIEW_ORDER: ReportView[] = ['movements', 'balances', 'consumption']

// Stable keys for the cold-load skeleton rows (static list → no index keys).
const SKELETON_ROWS = ['s1', 's2', 's3', 's4', 's5', 's6', 's7', 's8']

export function StockMovementsPage() {
  // strict: false so this component can be reused across multiple routes
  // that all share the same SearchSchema
  const search = useSearch({ strict: false }) as {
    period_from: string
    period_to: string
    preset: StockMovementsFilter['preset']
    view?: ReportView
    warehouse_ids?: number[]
    project_ids?: number[]
    group_ids?: number[]
  }
  const navigate = useNavigate()
  const view: ReportView = search.view ?? 'movements'

  const filter: StockMovementsFilter = {
    period_from: search.period_from,
    period_to: search.period_to,
    preset: search.preset,
    warehouse_ids: search.warehouse_ids ?? null,
    project_ids: search.project_ids ?? null,
    group_ids: search.group_ids ?? null,
  }

  const { data, isPlaceholderData } = useKeepPreviousQuery(stockMovementsReportQuery(filter))

  const onChange = (next: StockMovementsFilter) => {
    // cross-route reuse with strict:false — search type not inferable without `from`
    void navigate({
      search: (prev: Record<string, unknown>) => ({
        ...prev,
        period_from: next.period_from,
        period_to: next.period_to,
        preset: next.preset,
        warehouse_ids: next.warehouse_ids ?? undefined,
        project_ids: next.project_ids ?? undefined,
        group_ids: next.group_ids ?? undefined,
      }),
    } as never)
  }

  const onViewChange = (nextView: string) => {
    void navigate({
      search: (prev: Record<string, unknown>) => ({ ...prev, view: nextView }),
    } as never)
  }

  const meta = VIEW_META[view]
  // Stable reference so the memoised <ReportTable> skips re-render on dim toggle.
  const filteredRows = useMemo(() => (data ? filterRowsByView(data.rows, view) : []), [data, view])

  return (
    <>
      <PageHeader title={meta.title} subtitle={meta.subtitle} />
      <Tabs value={view} onValueChange={onViewChange} className="mb-4">
        <TabsList>
          {VIEW_ORDER.map((v) => (
            <TabsTrigger key={v} value={v}>
              {VIEW_META[v].tab}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>
      <ReportFiltersPanel value={filter} onChange={onChange} />
      {data ? (
        <>
          {/* keep-previous-data: while a new filter fetches, the prior rows
              stay visible and just dim — no Suspense fallback, no flash. */}
          <div
            className={cn(isPlaceholderData && 'pointer-events-none opacity-60 transition-opacity')}
          >
            <ReportTable rows={filteredRows} view={view} />
          </div>
          <p className="mt-3 text-xs text-muted-foreground">
            {messages.reports.generatedAt} {new Date(data.generated_at).toLocaleString('uk-UA')}
          </p>
        </>
      ) : (
        <ReportTableSkeleton />
      )}
    </>
  )
}

/** First-load placeholder (cold cache) — body-local so the Shell never blanks. */
function ReportTableSkeleton() {
  return (
    <div className="space-y-2">
      {SKELETON_ROWS.map((k) => (
        <Skeleton key={k} className="h-9 w-full" />
      ))}
    </div>
  )
}
