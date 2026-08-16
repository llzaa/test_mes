import { Button } from '@/components/ui/button'
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from '@/components/ui/dialog'
import { Input } from '@/components/ui/input'
import { Label } from '@/components/ui/label'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { projectsListQuery } from '@/features/projects/queries/projects-query'
import { formatApiError } from '@/lib/api/error'
import {
  appsInventoryApiListLots,
  appsInventoryApiListMaterialStockLots,
  appsInventoryApiListMsi,
  getAppsInventoryApiListLotsQueryKey,
  getAppsInventoryApiListMaterialStockLotsQueryKey,
  getAppsInventoryApiListMsiQueryKey,
} from '@/lib/api/generated/endpoints'
import type { TransferLineIn } from '@/lib/api/generated/types.ts/transferLineIn'
import { messages } from '@/lib/i18n/messages'
import { useQueries, useQuery, useSuspenseQuery } from '@tanstack/react-query'
import { useEffect, useState } from 'react'

type LineKind = 'material_lot' | 'remnant' | 'stock_item'

type LotItem = {
  id: number
  material_id: number
  warehouse_id: number | null
  length_mm: number
  quantity: number
}

type MsiItem = {
  id: number
  material_id: number
  warehouse_id: number | null
  length_mm: number
}

type StockItemItem = {
  id: number
  project_id: number
  item_kind: string
  code: string | null
  name: string | null
  warehouse_id: number | null
}

interface TransferLineEditorDialogProps {
  open: boolean
  onOpenChange: (open: boolean) => void
  sourceWarehouseId: number | null
  /** When set — replace this index, otherwise append. */
  editingIdx: number | null
  initial?: TransferLineIn | null
  onSubmit: (line: TransferLineIn) => Promise<void>
}

/**
 * Dialog для додавання/редагування рядка переміщення.
 *
 * Завантажує stock відфільтрований за `warehouse_id=sourceWarehouseId`. Після
 * ADR-0006 склад — чиста локація без проекту, тож у ньому може лежати stock
 * будь-якого власника: вмикаємо `include_cross_project_warehouses=true` для
 * матеріалу/обрізку (endpoint ігнорує project filter і фільтрує лише за
 * `warehouse_id`). `project_id` у path — лише routing-аргумент (будь-який
 * валідний проект). Деталі/вузли (`stock_item`) тягнемо через per-piece
 * StockItem-endpoint за тим самим `warehouse_id`.
 */
export function TransferLineEditorDialog({
  open,
  onOpenChange,
  sourceWarehouseId,
  editingIdx,
  initial,
  onSubmit,
}: TransferLineEditorDialogProps) {
  const { data: projects } = useSuspenseQuery(projectsListQuery())
  // Path param is pure routing after ADR-0006 (warehouses are project-less);
  // any valid project id works once we opt into cross-project warehouses.
  const projectIdForLookup = projects[0]?.id ?? 0
  const enableLookups = sourceWarehouseId != null && projectIdForLookup > 0

  const [kind, setKind] = useState<LineKind>('material_lot')
  const [targetId, setTargetId] = useState<string>('')
  const [qty, setQty] = useState<string>('1')
  const [notes, setNotes] = useState<string>('')
  const [err, setErr] = useState<string>('')

  // Reset state on open (with initial when editing).
  useEffect(() => {
    if (!open) return
    if (initial) {
      if (initial.material_stock_lot_id != null) {
        setKind('material_lot')
        setTargetId(String(initial.material_stock_lot_id))
      } else if (initial.material_stock_item_id != null) {
        setKind('remnant')
        setTargetId(String(initial.material_stock_item_id))
      } else if (initial.stock_item_id != null) {
        setKind('stock_item')
        setTargetId(String(initial.stock_item_id))
      } else {
        setKind('material_lot')
        setTargetId('')
      }
      setQty(String(initial.quantity))
      setNotes(initial.notes ?? '')
    } else {
      setKind('material_lot')
      setTargetId('')
      setQty('1')
      setNotes('')
    }
    setErr('')
  }, [open, initial])

  const lotsParams = {
    limit: 500,
    offset: 0,
    warehouse_id: sourceWarehouseId,
    include_cross_project_warehouses: true,
  }
  const { data: lotsPage } = useQuery({
    queryKey: getAppsInventoryApiListMaterialStockLotsQueryKey(projectIdForLookup, lotsParams),
    queryFn: async ({ signal }) =>
      (await appsInventoryApiListMaterialStockLots(projectIdForLookup, lotsParams, {
        signal,
      })) as unknown as { items: ReadonlyArray<LotItem> },
    enabled: enableLookups,
    staleTime: 15_000,
  })
  const lots: ReadonlyArray<LotItem> = lotsPage?.items ?? []

  const msiParams = {
    limit: 500,
    offset: 0,
    status: 'available',
    warehouse_id: sourceWarehouseId,
    include_cross_project_warehouses: true,
  }
  const { data: msiPage } = useQuery({
    queryKey: getAppsInventoryApiListMsiQueryKey(projectIdForLookup, msiParams),
    queryFn: async ({ signal }) =>
      (await appsInventoryApiListMsi(projectIdForLookup, msiParams, { signal })) as unknown as {
        items: ReadonlyArray<MsiItem>
      },
    enabled: enableLookups,
    staleTime: 15_000,
  })
  const msis: ReadonlyArray<MsiItem> = msiPage?.items ?? []

  // Per-piece part/assembly stock physically in the source warehouse. The
  // `list_lots` (StockItem) endpoint is hard-scoped to one project and has no
  // cross-project escape hatch (unlike MSL/MSI). Since ADR-0006 warehouses are
  // project-less locations, a warehouse can hold parts owned by ANY project — so
  // we fan out one query per project filtered by `warehouse_id` and union the
  // results. Operators re-stamp ownership via the header target-project picker.
  const stockItemParams = {
    limit: 500,
    offset: 0,
    status: 'available',
    warehouse_id: sourceWarehouseId,
  }
  const stockItemQueries = useQueries({
    queries: projects.map((p) => ({
      queryKey: getAppsInventoryApiListLotsQueryKey(p.id, stockItemParams),
      queryFn: async ({ signal }: { signal: AbortSignal }) =>
        (await appsInventoryApiListLots(p.id, stockItemParams, {
          signal,
        })) as unknown as { items: ReadonlyArray<StockItemItem> },
      enabled: enableLookups && kind === 'stock_item',
      staleTime: 15_000,
    })),
  })
  const stockItems: ReadonlyArray<StockItemItem> = stockItemQueries.flatMap(
    (q) => q.data?.items ?? [],
  )

  async function handleSubmit() {
    const tid = Number(targetId)
    const q = Number(qty)
    if (!Number.isFinite(tid) || tid <= 0) {
      setErr('Оберіть позицію зі складу.')
      return
    }
    if (!Number.isFinite(q) || q <= 0) {
      setErr('К-сть має бути > 0.')
      return
    }
    if (kind !== 'material_lot' && q !== 1) {
      setErr('Для обрізку чи деталі/вузла кількість має бути рівно 1.')
      return
    }
    const line: TransferLineIn = {
      material_stock_lot_id: kind === 'material_lot' ? tid : null,
      material_stock_item_id: kind === 'remnant' ? tid : null,
      stock_item_id: kind === 'stock_item' ? tid : null,
      quantity: q,
      notes,
    }
    try {
      await onSubmit(line)
      onOpenChange(false)
    } catch (e) {
      setErr(formatApiError(e))
    }
  }

  const t = messages.transfers

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="max-w-md">
        <DialogHeader>
          <DialogTitle>
            {editingIdx != null ? t.dialog.editLineTitle : t.dialog.addLineTitle}
          </DialogTitle>
          <DialogDescription>
            {sourceWarehouseId == null ? t.dialog.pickSource : t.dialog.addLineDescription}
          </DialogDescription>
        </DialogHeader>
        <div className="space-y-3">
          <div className="space-y-1">
            <Label htmlFor="transfer-line-kind">Тип джерела</Label>
            <Select
              value={kind}
              onValueChange={(v) => {
                setKind(v as LineKind)
                setTargetId('')
                if (v !== 'material_lot') setQty('1')
              }}
            >
              <SelectTrigger id="transfer-line-kind" size="sm" className="w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectItem value="material_lot">{t.fields.kindLot}</SelectItem>
                <SelectItem value="remnant">{t.fields.kindRemnant}</SelectItem>
                <SelectItem value="stock_item">{t.fields.kindStockItem}</SelectItem>
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1">
            <Label htmlFor="transfer-line-target">
              {kind === 'material_lot'
                ? t.fields.kindLot
                : kind === 'remnant'
                  ? t.fields.kindRemnant
                  : t.fields.kindStockItem}
            </Label>
            <Select
              value={targetId}
              onValueChange={(v) => setTargetId(v)}
              disabled={sourceWarehouseId == null}
            >
              <SelectTrigger id="transfer-line-target" size="sm" className="w-full">
                <SelectValue
                  placeholder={
                    sourceWarehouseId == null
                      ? 'Спочатку оберіть склад-джерело'
                      : kind === 'material_lot'
                        ? lots.length === 0
                          ? 'На складі немає лотів'
                          : 'Оберіть лот…'
                        : kind === 'remnant'
                          ? msis.length === 0
                            ? 'Обрізків немає'
                            : 'Оберіть обрізок…'
                          : stockItems.length === 0
                            ? 'Деталей/вузлів немає'
                            : 'Оберіть деталь/вузол…'
                  }
                />
              </SelectTrigger>
              <SelectContent>
                {kind === 'material_lot' &&
                  lots.map((l) => (
                    <SelectItem key={l.id} value={String(l.id)}>
                      #{l.id} · L={l.length_mm} мм · {l.quantity} шт
                    </SelectItem>
                  ))}
                {kind === 'remnant' &&
                  msis.map((m) => (
                    <SelectItem key={m.id} value={String(m.id)}>
                      MSI#{m.id} · L={m.length_mm} мм
                    </SelectItem>
                  ))}
                {kind === 'stock_item' &&
                  stockItems.map((s) => (
                    <SelectItem key={s.id} value={String(s.id)}>
                      SI#{s.id} · {s.code ?? s.name ?? s.item_kind}
                    </SelectItem>
                  ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-1">
            <Label htmlFor="transfer-line-qty">К-сть</Label>
            <Input
              id="transfer-line-qty"
              inputMode="numeric"
              value={qty}
              onChange={(e) => setQty(e.target.value)}
              disabled={kind !== 'material_lot'}
              placeholder="1"
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="transfer-line-notes">{t.fields.notes}</Label>
            <Input
              id="transfer-line-notes"
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Опціонально"
            />
          </div>
          {err && (
            <p className="text-xs text-destructive" role="alert">
              {err}
            </p>
          )}
        </div>
        <DialogFooter>
          <Button type="button" variant="ghost" onClick={() => onOpenChange(false)}>
            {t.actions.cancel}
          </Button>
          <Button type="button" onClick={() => void handleSubmit()}>
            {editingIdx != null ? t.actions.save : t.actions.addLine}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  )
}
