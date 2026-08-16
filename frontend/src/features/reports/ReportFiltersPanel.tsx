import { useQuery } from '@tanstack/react-query'
import { X } from 'lucide-react'
import { useEffect, useState } from 'react'

import { DocFilterBar } from '@/components/documents/doc-filter-bar'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { Tabs, TabsList, TabsTrigger } from '@/components/ui/tabs'
import { warehousesApi } from '@/features/references/api'
import { customFetch } from '@/lib/api/fetcher'
import type { NomenclatureGroupOut } from '@/lib/api/generated/types.ts/nomenclatureGroupOut'
import type { ProjectSchema } from '@/lib/api/generated/types.ts/projectSchema'
import { messages } from '@/lib/i18n/messages'

import { MultiSelectFilter, type MultiSelectOption } from './components/multi-select-filter'
import { PRESET_ORDER } from './presets'
import type { Preset, StockMovementsFilter } from './schemas'

interface Props {
  value: StockMovementsFilter
  onChange: (next: StockMovementsFilter) => void
}

/**
 * Live filter bar for stock-movement reports. Every control writes through
 * `onChange` immediately (URL-state filters, matching stock/deficit pages) —
 * no submit button. Built from the shared DocFilterBar + canonical primitives.
 */
export function ReportFiltersPanel({ value, onChange }: Props) {
  const set = (patch: Partial<StockMovementsFilter>) => onChange({ ...value, ...patch })
  const ids = (next: number[]) => (next.length ? next : null)

  const { data: warehouses, isLoading: warehousesLoading } = useQuery({
    queryKey: ['references', 'warehouses'],
    queryFn: () => warehousesApi.list(),
  })
  const { data: projects, isLoading: projectsLoading } = useQuery({
    queryKey: ['references', 'projects'],
    queryFn: () => customFetch<ProjectSchema[]>('/api/projects'),
  })
  const { data: groups, isLoading: groupsLoading } = useQuery({
    queryKey: ['references', 'nomenclature-groups'],
    queryFn: () => customFetch<NomenclatureGroupOut[]>('/api/nomenclature-groups/'),
  })

  const warehouseOptions: MultiSelectOption[] =
    warehouses?.map((w) => ({ value: w.id, label: w.name, hint: w.code })) ?? []
  const projectOptions: MultiSelectOption[] =
    projects?.map((p) => ({ value: p.id, label: p.name, hint: p.code })) ?? []
  const groupOptions: MultiSelectOption[] =
    groups?.map((g) => ({ value: g.id, label: g.name })) ?? []

  const isActive =
    (value.warehouse_ids?.length ?? 0) > 0 ||
    (value.project_ids?.length ?? 0) > 0 ||
    (value.group_ids?.length ?? 0) > 0 ||
    value.preset !== 'by_warehouse'

  const reset = () =>
    set({ warehouse_ids: null, project_ids: null, group_ids: null, preset: 'by_warehouse' })

  return (
    <DocFilterBar>
      <label className="flex items-center gap-1.5 text-sm" htmlFor="report-period-from">
        <span className="text-muted-foreground">{messages.reports.filters.periodFrom}</span>
        <DebouncedDateInput
          id="report-period-from"
          value={value.period_from}
          onCommit={(v) => set({ period_from: v })}
          className="h-9 w-[150px]"
        />
      </label>
      <label className="flex items-center gap-1.5 text-sm" htmlFor="report-period-to">
        <span className="text-muted-foreground">{messages.reports.filters.periodTo}</span>
        <DebouncedDateInput
          id="report-period-to"
          value={value.period_to}
          onCommit={(v) => set({ period_to: v })}
          className="h-9 w-[150px]"
        />
      </label>

      <MultiSelectFilter
        label={messages.reports.filters.warehouse}
        options={warehouseOptions}
        selected={value.warehouse_ids ?? []}
        onChange={(next) => set({ warehouse_ids: ids(next) })}
        disabled={warehousesLoading}
      />
      <MultiSelectFilter
        label={messages.reports.filters.project}
        options={projectOptions}
        selected={value.project_ids ?? []}
        onChange={(next) => set({ project_ids: ids(next) })}
        disabled={projectsLoading}
      />
      <MultiSelectFilter
        label={messages.reports.filters.group}
        options={groupOptions}
        selected={value.group_ids ?? []}
        onChange={(next) => set({ group_ids: ids(next) })}
        disabled={groupsLoading}
        contentWidth="w-[320px]"
      />

      <Tabs
        value={value.preset}
        onValueChange={(v) => set({ preset: v as Preset })}
        className="ml-auto"
      >
        <TabsList variant="pill" aria-label={messages.reports.filters.grouping}>
          {PRESET_ORDER.map((preset) => (
            <TabsTrigger key={preset} value={preset}>
              {messages.reports.grouping[preset]}
            </TabsTrigger>
          ))}
        </TabsList>
      </Tabs>

      {isActive && (
        <Button type="button" variant="ghost" size="sm" onClick={reset}>
          <X size={14} /> {messages.reports.filters.reset}
        </Button>
      )}
    </DocFilterBar>
  )
}

/**
 * Native `<input type="date">` edited locally and committed after a short
 * debounce — so picking from the calendar, typing, or holding a spinner fires
 * ONE navigate+refetch instead of one per intermediate value. Commit happens
 * on value change (no blur needed — the calendar picker doesn't blur the
 * input), resyncs from the URL value, and never commits an empty date (the
 * report's period must stay populated). Mirrors `stock-search.tsx`.
 */
function DebouncedDateInput({
  id,
  value,
  onCommit,
  className,
  debounceMs = 300,
}: {
  id: string
  value: string
  onCommit: (next: string) => void
  className?: string
  debounceMs?: number
}) {
  const [local, setLocal] = useState(value)
  useEffect(() => setLocal(value), [value])
  useEffect(() => {
    if (!local || local === value) return
    const h = setTimeout(() => onCommit(local), debounceMs)
    return () => clearTimeout(h)
  }, [local, value, onCommit, debounceMs])
  return (
    <Input
      id={id}
      type="date"
      value={local}
      onChange={(e) => setLocal(e.target.value)}
      className={className}
    />
  )
}
