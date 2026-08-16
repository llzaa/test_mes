import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import { Checkbox } from '@/components/ui/checkbox'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Switch } from '@/components/ui/switch'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'
import { projectMaterialsQuery, projectPartsQuery } from '@/features/bom/queries/bom-query'
import { useBulkFillTaskLinesFromMaterial } from '@/features/work-orders/hooks/use-bulk-fill-task-lines-from-material'
import { materialStockLotsListQuery } from '@/features/work-orders/queries/material-stock-lots-query'
import { projectDeficitsQuery } from '@/features/work-orders/queries/work-order-detail-query'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { useQuery } from '@tanstack/react-query'
import { ArrowDown, ArrowUp, ArrowUpDown } from 'lucide-react'
import { useEffect, useMemo, useState } from 'react'

interface MaterialAutoFillDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  workOrderId: number
  projectId: number
  /** Part IDs already present in this WO's task_lines (skip-existing source). */
  existingPartIds: ReadonlySet<number>
}

type SortKey = 'material' | 'partsCount' | 'deficit' | 'stock'
type SortDir = 'asc' | 'desc'

interface MaterialRow {
  material_id: number
  code: string
  name: string
  parts_count: number
  deficit_total: number
  stock_qty_total: number
  /** Stock whose lot already belongs to this project (consumable without Transfer). */
  stock_qty_own: number
  /** Stock owned by another project OR ownerless (lot.project_id != WO project) — requires Transfer. */
  stock_qty_cross: number
}

interface PreviewPart {
  part_id: number
  name: string
  code: string
  length_mm: number | null
  deficit: number
}

const m = messages.workOrders.materialAutoFill

export function MaterialAutoFillDialog({
  open,
  onOpenChange,
  workOrderId,
  projectId,
  existingPartIds,
}: MaterialAutoFillDialogProps) {
  const partsQ = useQuery(projectPartsQuery(projectId))
  const materialsQ = useQuery(projectMaterialsQuery(projectId))
  const deficitsQ = useQuery(projectDeficitsQuery(projectId))
  // Fetch ALL lots of every material regardless of ownership. T11 +
  // ADR-0006: `include_cross_project_warehouses` surfaces lots whose own
  // `lot.project_id` differs from the WO project (foreign OR ownerless/NULL)
  // with `requires_transfer=true` so the operator sees they exist but need a
  // Transfer (project re-stamp) before consumption.
  const lotsQ = useQuery(
    materialStockLotsListQuery(projectId, {
      limit: 1000,
      include_cross_project_warehouses: true,
    }),
  )

  const [selectedMaterialId, setSelectedMaterialId] = useState<number | null>(null)
  const [selectedPartIds, setSelectedPartIds] = useState<ReadonlySet<number>>(() => new Set())
  const [search, setSearch] = useState('')
  const [deficitOnly, setDeficitOnly] = useState(true)
  const [stockOnly, setStockOnly] = useState(false)
  const [sortKey, setSortKey] = useState<SortKey>('deficit')
  const [sortDir, setSortDir] = useState<SortDir>('desc')

  const mutation = useBulkFillTaskLinesFromMaterial(workOrderId)

  useEffect(() => {
    if (!open) {
      setSelectedMaterialId(null)
      setSelectedPartIds(new Set())
      setSearch('')
      setDeficitOnly(true)
      setStockOnly(false)
      setSortKey('deficit')
      setSortDir('desc')
    }
  }, [open])

  const deficitByPartId = useMemo(() => {
    const map = new Map<number, number>()
    for (const p of deficitsQ.data?.parts_index ?? []) {
      map.set(p.id, p.deficit)
    }
    return map
  }, [deficitsQ.data])

  const stockByMaterial = useMemo(() => {
    const map = new Map<number, { own: number; cross: number }>()
    for (const lot of lotsQ.data?.items ?? []) {
      const cur = map.get(lot.material_id) ?? { own: 0, cross: 0 }
      if (lot.requires_transfer) cur.cross += lot.quantity
      else cur.own += lot.quantity
      map.set(lot.material_id, cur)
    }
    return map
  }, [lotsQ.data])

  /** Aggregate Part rows by material_id, joined with deficit + stock. */
  const allMaterialRows: MaterialRow[] = useMemo(() => {
    const parts = partsQ.data ?? []
    const materials = materialsQ.data ?? []
    const materialById = new Map(materials.map((mat) => [mat.id, mat]))
    const byMat = new Map<number, { parts_count: number; deficit_total: number }>()
    for (const part of parts) {
      const cur = byMat.get(part.material_id) ?? { parts_count: 0, deficit_total: 0 }
      cur.parts_count += 1
      cur.deficit_total += deficitByPartId.get(part.id) ?? 0
      byMat.set(part.material_id, cur)
    }
    const rows: MaterialRow[] = []
    for (const [material_id, agg] of byMat) {
      const meta = materialById.get(material_id)
      if (!meta) continue
      const stock = stockByMaterial.get(material_id) ?? { own: 0, cross: 0 }
      rows.push({
        material_id,
        code: meta.code,
        name: meta.name,
        parts_count: agg.parts_count,
        deficit_total: agg.deficit_total,
        stock_qty_total: stock.own + stock.cross,
        stock_qty_own: stock.own,
        stock_qty_cross: stock.cross,
      })
    }
    return rows
  }, [partsQ.data, materialsQ.data, deficitByPartId, stockByMaterial])

  const filteredMaterialRows = useMemo(() => {
    const q = search.trim().toLowerCase()
    const rows = allMaterialRows.filter((r) => {
      if (deficitOnly && r.deficit_total <= 0) return false
      if (stockOnly && r.stock_qty_total <= 0) return false
      if (q && !r.code.toLowerCase().includes(q) && !r.name.toLowerCase().includes(q)) return false
      return true
    })
    const sign = sortDir === 'desc' ? -1 : 1
    rows.sort((a, b) => {
      let cmp = 0
      if (sortKey === 'material') cmp = a.code.localeCompare(b.code)
      else if (sortKey === 'partsCount') cmp = a.parts_count - b.parts_count
      else if (sortKey === 'deficit') cmp = a.deficit_total - b.deficit_total
      else cmp = a.stock_qty_total - b.stock_qty_total
      return cmp * sign
    })
    return rows
  }, [allMaterialRows, search, deficitOnly, stockOnly, sortKey, sortDir])

  /** When a material is selected, expose the still-relevant Parts (deficit > 0
   *  & not already in task_lines) for the preview pane. */
  const previewParts: PreviewPart[] = useMemo(() => {
    if (selectedMaterialId == null) return []
    const parts = partsQ.data ?? []
    const result: PreviewPart[] = []
    for (const part of parts) {
      if (part.material_id !== selectedMaterialId) continue
      if (existingPartIds.has(part.id)) continue
      const deficit = deficitByPartId.get(part.id) ?? 0
      if (deficit <= 0) continue
      result.push({
        part_id: part.id,
        name: part.name,
        code: part.code,
        length_mm: part.length_mm,
        deficit,
      })
    }
    result.sort((a, b) => a.name.localeCompare(b.name))
    return result
  }, [partsQ.data, selectedMaterialId, deficitByPartId, existingPartIds])

  /** Initialise selection at material-pick time only.
   *  Preserves user's manual checkbox toggles if deficits refetch later. */
  const handleSelectMaterial = (row: MaterialRow) => {
    // T11: material whose stock is ONLY foreign/ownerless (not yet in this
    // project) cannot be chosen — operator must Transfer (re-stamp) first.
    if (row.stock_qty_own === 0 && row.stock_qty_cross > 0) return
    setSelectedMaterialId(row.material_id)
    const parts = partsQ.data ?? []
    const ids: number[] = []
    for (const part of parts) {
      if (part.material_id !== row.material_id) continue
      if (existingPartIds.has(part.id)) continue
      const deficit = deficitByPartId.get(part.id) ?? 0
      if (deficit <= 0) continue
      ids.push(part.id)
    }
    setSelectedPartIds(new Set(ids))
  }

  const toggleSort = (key: SortKey) => {
    if (sortKey === key) {
      setSortDir((d) => (d === 'desc' ? 'asc' : 'desc'))
    } else {
      setSortKey(key)
      setSortDir(key === 'material' ? 'asc' : 'desc')
    }
  }

  const sortIcon = (key: SortKey) => {
    if (sortKey !== key)
      return <ArrowUpDown className="ml-1 inline size-3 opacity-50" aria-hidden />
    return sortDir === 'desc' ? (
      <ArrowDown className="ml-1 inline size-3" aria-hidden />
    ) : (
      <ArrowUp className="ml-1 inline size-3" aria-hidden />
    )
  }

  const selectedCount = selectedPartIds.size
  const canSubmit = selectedMaterialId != null && selectedCount > 0 && !mutation.isPending

  const handleSubmit = async () => {
    if (selectedMaterialId == null || selectedCount === 0) return
    const part_quantities = previewParts
      .filter((p) => selectedPartIds.has(p.part_id))
      .map((p) => ({ part_id: p.part_id, quantity: p.deficit }))
    try {
      await mutation.mutateAsync({
        workOrderId,
        data: { material_id: selectedMaterialId, part_quantities },
      })
      onOpenChange(false)
    } catch {
      /* error toast already surfaced by hook */
    }
  }

  const selectedMaterialMeta = selectedMaterialId
    ? allMaterialRows.find((r) => r.material_id === selectedMaterialId)
    : undefined

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent
        className="flex max-h-[90vh] w-[min(96vw,1240px)] flex-col gap-3 p-4 sm:max-w-none"
        showCloseButton={false}
      >
        <DialogHeader className="flex flex-row items-center justify-between gap-2 pr-1">
          <DialogTitle className="text-base">{m.dialogTitle}</DialogTitle>
          <DialogDescription className="sr-only">{m.dialogTitle}</DialogDescription>
        </DialogHeader>

        <div className="grid min-h-0 flex-1 grid-cols-1 gap-3 md:grid-cols-2">
          {/* ─── LEFT: materials table ─── */}
          <div className="flex min-h-0 min-w-0 flex-col gap-2 rounded-md border border-border bg-bg-card p-3">
            <div className="flex flex-wrap items-center gap-x-3 gap-y-2">
              <Input
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder={m.search}
                className="h-8 flex-1 min-w-[200px]"
                data-testid="autofill-search"
              />
              <div className="flex items-center gap-x-3 gap-y-1 text-xs">
                <div className="flex items-center gap-1.5">
                  <Switch
                    id="autofill-toggle-deficit"
                    checked={deficitOnly}
                    onCheckedChange={setDeficitOnly}
                  />
                  <label htmlFor="autofill-toggle-deficit" className="cursor-pointer">
                    {m.filterDeficitOnly}
                  </label>
                </div>
                <div className="flex items-center gap-1.5">
                  <Switch
                    id="autofill-toggle-stock"
                    checked={stockOnly}
                    onCheckedChange={setStockOnly}
                  />
                  <label htmlFor="autofill-toggle-stock" className="cursor-pointer">
                    {m.filterStockOnly}
                  </label>
                </div>
              </div>
            </div>

            <div className="min-h-0 flex-1 overflow-auto rounded border border-border">
              <Table className="text-xs">
                <TableHeader className="sticky top-0 z-10 bg-bg-card shadow-[0_1px_0_var(--color-border)]">
                  <TableRow>
                    <TableHead
                      className="h-9 cursor-pointer select-none px-2"
                      onClick={() => toggleSort('material')}
                    >
                      {m.columns.material}
                      {sortIcon('material')}
                    </TableHead>
                    <TableHead
                      className="h-9 w-[72px] cursor-pointer select-none px-2 text-right"
                      onClick={() => toggleSort('partsCount')}
                    >
                      {m.columns.partsCount}
                      {sortIcon('partsCount')}
                    </TableHead>
                    <TableHead
                      className="h-9 w-[78px] cursor-pointer select-none px-2 text-right"
                      onClick={() => toggleSort('deficit')}
                    >
                      {m.columns.deficit}
                      {sortIcon('deficit')}
                    </TableHead>
                    <TableHead
                      className="h-9 w-[88px] cursor-pointer select-none px-2 text-right"
                      onClick={() => toggleSort('stock')}
                    >
                      {m.columns.stock}
                      {sortIcon('stock')}
                    </TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {filteredMaterialRows.length === 0 ? (
                    <TableRow>
                      <TableCell colSpan={4} className="py-6 text-center text-muted-foreground">
                        {m.noMaterials}
                      </TableCell>
                    </TableRow>
                  ) : (
                    filteredMaterialRows.map((row) => {
                      const onlyCross = row.stock_qty_own === 0 && row.stock_qty_cross > 0
                      const hasCross = row.stock_qty_cross > 0
                      return (
                        <TableRow
                          key={row.material_id}
                          data-selected={selectedMaterialId === row.material_id}
                          data-testid={`autofill-material-row-${row.material_id}`}
                          data-requires-transfer={onlyCross ? 'true' : undefined}
                          aria-disabled={onlyCross || undefined}
                          onClick={() => handleSelectMaterial(row)}
                          className={cn(
                            'cursor-pointer',
                            selectedMaterialId === row.material_id && 'bg-accent',
                            onlyCross && 'cursor-not-allowed opacity-60',
                          )}
                        >
                          <TableCell className="min-w-0 px-2 py-1.5">
                            <div className="flex flex-col">
                              <div className="flex items-center gap-1.5">
                                <span className="truncate font-medium">{row.name}</span>
                                {hasCross && (
                                  <TooltipProvider>
                                    <Tooltip>
                                      <TooltipTrigger asChild>
                                        <Badge
                                          variant="outline"
                                          className="shrink-0 cursor-help text-[10px]"
                                          data-testid={`autofill-cross-badge-${row.material_id}`}
                                        >
                                          {m.requiresTransferBadge}
                                        </Badge>
                                      </TooltipTrigger>
                                      <TooltipContent className="max-w-[280px]">
                                        {onlyCross ? m.rowDisabledHint : m.crossProjectHint}
                                      </TooltipContent>
                                    </Tooltip>
                                  </TooltipProvider>
                                )}
                              </div>
                              <span className="truncate font-mono text-[10px] text-muted-foreground">
                                {row.code}
                              </span>
                            </div>
                          </TableCell>
                          <TableCell className="px-2 py-1.5 text-right font-mono tabular-nums">
                            {row.parts_count}
                          </TableCell>
                          <TableCell
                            className={cn(
                              'px-2 py-1.5 text-right font-mono tabular-nums',
                              row.deficit_total > 0 && 'text-destructive',
                            )}
                          >
                            {row.deficit_total}
                          </TableCell>
                          <TableCell className="px-2 py-1.5 text-right font-mono tabular-nums">
                            <div className="flex flex-col items-end">
                              <span>{row.stock_qty_total}</span>
                              {hasCross && (
                                <span className="text-[10px] text-muted-foreground">
                                  {m.crossProjectStockLabel(row.stock_qty_cross)}
                                </span>
                              )}
                            </div>
                          </TableCell>
                        </TableRow>
                      )
                    })
                  )}
                </TableBody>
              </Table>
            </div>
          </div>

          {/* ─── RIGHT: preview ─── */}
          <div className="flex min-h-0 min-w-0 flex-col gap-2 rounded-md border border-border bg-bg-card p-3">
            {selectedMaterialId == null ? (
              <div className="grid h-full min-h-[260px] place-items-center rounded border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
                {m.previewPlaceholder}
              </div>
            ) : previewParts.length === 0 ? (
              <div className="grid h-full min-h-[260px] place-items-center rounded border border-dashed border-border p-6 text-center text-sm text-muted-foreground">
                {m.previewEmpty}
              </div>
            ) : (
              <>
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div className="flex min-w-0 flex-col">
                    <div className="text-sm font-medium">{m.previewHeading}</div>
                    {selectedMaterialMeta && (
                      <div className="truncate font-mono text-[11px] text-muted-foreground">
                        {selectedMaterialMeta.name} · {selectedMaterialMeta.code}
                      </div>
                    )}
                  </div>
                  <div className="flex items-center gap-2">
                    <span className="text-xs text-muted-foreground">
                      {selectedCount} / {previewParts.length}
                    </span>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      onClick={() =>
                        setSelectedPartIds(new Set(previewParts.map((p) => p.part_id)))
                      }
                      data-testid="autofill-select-all"
                    >
                      {m.selectAll}
                    </Button>
                    <Button
                      type="button"
                      size="sm"
                      variant="ghost"
                      onClick={() => setSelectedPartIds(new Set())}
                      data-testid="autofill-select-none"
                    >
                      {m.selectNone}
                    </Button>
                  </div>
                </div>

                <div className="min-h-0 flex-1 overflow-auto rounded border border-border">
                  <Table className="text-xs">
                    <TableHeader className="sticky top-0 z-10 bg-bg-card shadow-[0_1px_0_var(--color-border)]">
                      <TableRow>
                        <TableHead className="h-9 w-9 px-2" />
                        <TableHead className="h-9 px-2">{m.previewColumns.name}</TableHead>
                        <TableHead className="h-9 w-[84px] px-2 text-right">
                          {m.previewColumns.length}
                        </TableHead>
                        <TableHead className="h-9 w-[80px] px-2 text-right">
                          {m.previewColumns.qty}
                        </TableHead>
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {previewParts.map((p) => {
                        const checked = selectedPartIds.has(p.part_id)
                        const toggle = () => {
                          setSelectedPartIds((prev) => {
                            const next = new Set(prev)
                            if (next.has(p.part_id)) next.delete(p.part_id)
                            else next.add(p.part_id)
                            return next
                          })
                        }
                        return (
                          <TableRow
                            key={p.part_id}
                            data-testid={`autofill-part-row-${p.part_id}`}
                            onClick={toggle}
                            className="cursor-pointer"
                          >
                            <TableCell className="px-2 py-1.5">
                              <Checkbox
                                checked={checked}
                                onCheckedChange={toggle}
                                aria-label={p.name}
                              />
                            </TableCell>
                            <TableCell className="min-w-0 px-2 py-1.5">
                              <div className="flex flex-col">
                                <span className="truncate">{p.name}</span>
                                <span className="truncate font-mono text-[10px] text-muted-foreground">
                                  {p.code}
                                </span>
                              </div>
                            </TableCell>
                            <TableCell className="px-2 py-1.5 text-right font-mono tabular-nums">
                              {p.length_mm == null ? '—' : `${p.length_mm} мм`}
                            </TableCell>
                            <TableCell className="px-2 py-1.5 text-right font-mono tabular-nums">
                              {p.deficit}
                            </TableCell>
                          </TableRow>
                        )
                      })}
                    </TableBody>
                  </Table>
                </div>
              </>
            )}
          </div>
        </div>

        <DialogFooter className="mt-1">
          <Button
            type="button"
            variant="outline"
            onClick={() => onOpenChange(false)}
            disabled={mutation.isPending}
          >
            {m.cancel}
          </Button>
          <Button
            type="button"
            onClick={handleSubmit}
            disabled={!canSubmit}
            data-testid="autofill-submit"
          >
            {mutation.isPending ? m.submitting : m.submit(selectedCount)}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
