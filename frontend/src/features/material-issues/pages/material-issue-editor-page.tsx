import {
  DocBanner,
  DocEditorShell,
  DocField,
  DocLineTable,
  DocLineTableHead,
  DocLinesEmpty,
  DocSection,
} from '@/components/documents'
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
import {
  projectAssembliesQuery,
  projectMaterialsQuery,
  projectPartsQuery,
} from '@/features/bom/queries/bom-query'
import { projectsListQuery } from '@/features/projects/queries/projects-query'
import { usersListQuery } from '@/features/references/users/users-query'
import { workOrdersListQuery } from '@/features/work-orders/queries/work-orders-list-query'
import { formatApiError } from '@/lib/api/error'
import {
  appsInventoryApiListLots,
  appsInventoryApiListMaterialStockLots,
  appsInventoryApiListMsi,
  getAppsInventoryApiListLotsQueryKey,
  getAppsInventoryApiListMaterialStockLotsQueryKey,
  getAppsInventoryApiListMsiQueryKey,
} from '@/lib/api/generated/endpoints'
import type { MaterialIssueLineIn } from '@/lib/api/generated/types.ts/materialIssueLineIn'
import { formatDate } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { useQuery, useSuspenseQuery } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { FileText, Info, Layers, PackageCheck, Pencil, Plus, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { flushSync } from 'react-dom'
import { toast } from 'sonner'
import { SourceWarehouseSelect } from '../components/source-warehouse-select'
import {
  useDeleteMaterialIssue,
  usePostMaterialIssue,
  useUnpostMaterialIssue,
  useUpdateMaterialIssue,
} from '../mutations/use-material-issue-mutations'
import { materialIssueDetailQuery } from '../queries/material-issue-queries'

interface MaterialIssueEditorPageProps {
  materialIssueId: number
}

const LINE_COLUMNS = [
  { key: 'idx', label: messages.materialIssues.lineColumns.number },
  { key: 'name', label: messages.materialIssues.lineColumns.name },
  { key: 'length', label: messages.materialIssues.lineColumns.length, align: 'right' as const },
  { key: 'qty', label: messages.materialIssues.lineColumns.qty, align: 'right' as const },
  { key: 'unit', label: messages.materialIssues.lineColumns.unit },
  { key: 'warehouse', label: messages.materialIssues.lineColumns.warehouse },
  { key: 'marker', label: messages.materialIssues.lineColumns.marker },
]

/**
 * MIN editor — mockup parity (Phase 13 / ADR-0003 Iter 2).
 *
 * Кожен документ створюється через `POST /api/material-issues/drafts/` з
 * порожнім body — editor відкривається на per-id URL з порожніми полями.
 * Кожне поле header'у і кожне поле lines PATCH'иться на blur/change через
 * `useUpdateMaterialIssue`.
 *
 * Mockup: `MES Design System/ui_kits/mes-app/screens/documents/MaterialIssueNotes.jsx`.
 */
export function MaterialIssueEditorPage({ materialIssueId }: MaterialIssueEditorPageProps) {
  const navigate = useNavigate()
  const { data: note } = useSuspenseQuery(materialIssueDetailQuery(materialIssueId))
  const { data: projects } = useSuspenseQuery(projectsListQuery())
  const { data: users } = useSuspenseQuery(usersListQuery())
  const { data: woPage } = useSuspenseQuery(workOrdersListQuery({ limit: 500, offset: 0 }))

  const status = (note.status as 'draft' | 'posted') ?? 'draft'
  const readonly = status === 'posted'

  const updateMut = useUpdateMaterialIssue()
  const postMut = usePostMaterialIssue()
  const unpostMut = useUnpostMaterialIssue()
  const deleteMut = useDeleteMaterialIssue()

  const project = projects.find((p) => p.id === note.project_id)
  const wo =
    note.work_order_id != null ? woPage.items.find((w) => w.id === note.work_order_id) : null
  const recipient = users.find((u) => u.id === note.recipient_id)
  const storekeeper = users.find((u) => u.id === note.storekeeper_id)

  const docId = note.number
  const lineCount = note.lines.length
  const crossErr = wo != null && note.project_id != null && wo.project_id !== note.project_id
  const canPost =
    note.project_id != null &&
    note.recipient_id != null &&
    note.source_warehouse_id != null &&
    !crossErr &&
    lineCount > 0

  const woOptions = useMemo(
    () =>
      note.project_id == null ? [] : woPage.items.filter((w) => w.project_id === note.project_id),
    [note.project_id, woPage.items],
  )

  async function patch(payload: Partial<Record<string, unknown>>) {
    try {
      await updateMut.mutateAsync({ materialIssueId, data: payload as never })
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  async function handlePost() {
    try {
      await postMut.mutateAsync({ materialIssueId })
      toast.success(`${docId} проведено`)
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  async function handleUnpost() {
    try {
      await unpostMut.mutateAsync({ materialIssueId })
      toast.success(`${docId} розпроведено`)
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  async function handleDelete() {
    try {
      await deleteMut.mutateAsync({ materialIssueId })
      toast.success(`Чернетку ${docId} видалено`)
      navigate({ to: '/material-issues/' })
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  const [addOpen, setAddOpen] = useState(false)
  const [addKind, setAddKind] = useState<'material_lot' | 'remnant' | 'stock_item'>('material_lot')
  const [addTargetId, setAddTargetId] = useState<string>('')
  const [addQty, setAddQty] = useState<string>('1')
  const [addNotes, setAddNotes] = useState<string>('')
  const [addErr, setAddErr] = useState<string>('')
  /** null = add mode; number = index of the line being edited (replace-in-place). */
  const [editingIdx, setEditingIdx] = useState<number | null>(null)

  const projectIdForLookup = note.project_id ?? 0
  const enableProjectLookups = note.project_id != null
  /**
   * T7: фільтр по `source_warehouse` — лінії можуть посилатися лише на лоти /
   * обрізки / штуки у обраному складі джерелі. Без warehouse — показуємо всі
   * у проекті (user обирає warehouse перед додаванням).
   */
  const sourceWarehouseId = note.source_warehouse_id

  const { data: lotsPage } = useQuery({
    queryKey: getAppsInventoryApiListMaterialStockLotsQueryKey(projectIdForLookup, {
      limit: 500,
      offset: 0,
    }),
    queryFn: async ({ signal }) =>
      (await appsInventoryApiListMaterialStockLots(
        projectIdForLookup,
        { limit: 500, offset: 0 },
        { signal },
      )) as unknown as {
        items: ReadonlyArray<{
          id: number
          material_id: number
          warehouse_id: number | null
          length_mm: number
          quantity: number
        }>
      },
    enabled: enableProjectLookups,
    staleTime: 30_000,
  })
  const lotsAll = lotsPage?.items ?? []
  const lots = useMemo(
    () =>
      sourceWarehouseId != null
        ? lotsAll.filter((l) => l.warehouse_id === sourceWarehouseId)
        : lotsAll,
    [lotsAll, sourceWarehouseId],
  )

  const { data: msiPage } = useQuery({
    queryKey: getAppsInventoryApiListMsiQueryKey(projectIdForLookup, {
      limit: 500,
      offset: 0,
      status: 'available',
    }),
    queryFn: async ({ signal }) =>
      (await appsInventoryApiListMsi(
        projectIdForLookup,
        { limit: 500, offset: 0, status: 'available' },
        { signal },
      )) as unknown as {
        items: ReadonlyArray<{
          id: number
          material_id: number
          warehouse_id: number | null
          length_mm: number
        }>
      },
    enabled: enableProjectLookups,
    staleTime: 30_000,
  })
  const msisAll = msiPage?.items ?? []
  const msis = useMemo(
    () =>
      sourceWarehouseId != null
        ? msisAll.filter((m) => m.warehouse_id === sourceWarehouseId)
        : msisAll,
    [msisAll, sourceWarehouseId],
  )

  const { data: stockLotsPage } = useQuery({
    queryKey: getAppsInventoryApiListLotsQueryKey(projectIdForLookup, {
      limit: 500,
      offset: 0,
    }),
    queryFn: async ({ signal }) =>
      (await appsInventoryApiListLots(
        projectIdForLookup,
        { limit: 500, offset: 0 },
        { signal },
      )) as unknown as {
        items: ReadonlyArray<{
          id: number
          item_kind: string
          part_id: number | null
          assembly_id: number | null
          warehouse_id: number | null
          quantity: number
        }>
      },
    enabled: enableProjectLookups,
    staleTime: 30_000,
  })
  const stockLotsAllItems = stockLotsPage?.items ?? []
  const stockLots = useMemo(
    () =>
      sourceWarehouseId != null
        ? stockLotsAllItems.filter((s) => s.warehouse_id === sourceWarehouseId)
        : stockLotsAllItems,
    [stockLotsAllItems, sourceWarehouseId],
  )

  const { data: materialsCatalog = [] } = useQuery({
    ...projectMaterialsQuery(projectIdForLookup),
    enabled: enableProjectLookups,
  })
  const { data: partsCatalog = [] } = useQuery({
    ...projectPartsQuery(projectIdForLookup),
    enabled: enableProjectLookups,
  })
  const { data: assembliesCatalog = [] } = useQuery({
    ...projectAssembliesQuery(projectIdForLookup),
    enabled: enableProjectLookups,
  })

  const materialById = useMemo(
    () => new Map(materialsCatalog.map((m) => [m.id, m])),
    [materialsCatalog],
  )
  const partById = useMemo(() => new Map(partsCatalog.map((p) => [p.id, p])), [partsCatalog])
  const assemblyById = useMemo(
    () => new Map(assembliesCatalog.map((a) => [a.id, a])),
    [assembliesCatalog],
  )
  const lotById = useMemo(() => new Map(lots.map((l) => [l.id, l])), [lots])
  const msiById = useMemo(() => new Map(msis.map((m) => [m.id, m])), [msis])
  const stockItemById = useMemo(() => new Map(stockLots.map((s) => [s.id, s])), [stockLots])

  function extractLineFields(line: {
    material_stock_lot_id: number | null
    material_stock_item_id: number | null
    stock_item_id: number | null
  }): { name: string; lengthMm: number | null; marker: string } {
    if (line.material_stock_lot_id != null) {
      const lot = lotById.get(line.material_stock_lot_id)
      if (lot) {
        const mat = materialById.get(lot.material_id)
        return {
          name: mat?.name ?? `Лот #${lot.id}`,
          lengthMm: lot.length_mm,
          marker: `${mat?.code ?? '—'} / MSL#${lot.id}`,
        }
      }
      return {
        name: `Лот #${line.material_stock_lot_id}`,
        lengthMm: null,
        marker: `MSL#${line.material_stock_lot_id}`,
      }
    }
    if (line.material_stock_item_id != null) {
      const msi = msiById.get(line.material_stock_item_id)
      if (msi) {
        const mat = materialById.get(msi.material_id)
        return {
          name: mat?.name ?? `Обрізок #${msi.id}`,
          lengthMm: msi.length_mm,
          marker: `${mat?.code ?? '—'} / MSI#${msi.id}`,
        }
      }
      return {
        name: `Обрізок #${line.material_stock_item_id}`,
        lengthMm: null,
        marker: `MSI#${line.material_stock_item_id}`,
      }
    }
    if (line.stock_item_id != null) {
      const sl = stockItemById.get(line.stock_item_id)
      if (sl) {
        if (sl.part_id != null) {
          const part = partById.get(sl.part_id)
          return {
            name: part?.name ?? `Деталь #${sl.id}`,
            lengthMm: null,
            marker: `${part?.code ?? '—'} / SI#${sl.id}`,
          }
        }
        if (sl.assembly_id != null) {
          const asm = assemblyById.get(sl.assembly_id)
          return {
            name: asm?.name ?? `Вузол #${sl.id}`,
            lengthMm: null,
            marker: `${asm?.code ?? '—'} / SI#${sl.id}`,
          }
        }
        return { name: `StockItem #${sl.id}`, lengthMm: null, marker: `SI#${sl.id}` }
      }
      return {
        name: `StockItem #${line.stock_item_id}`,
        lengthMm: null,
        marker: `SI#${line.stock_item_id}`,
      }
    }
    return { name: '—', lengthMm: null, marker: '—' }
  }

  function openAddLine() {
    setEditingIdx(null)
    setAddKind('material_lot')
    setAddTargetId('')
    setAddQty('1')
    setAddNotes('')
    setAddErr('')
    setAddOpen(true)
  }

  function openEditLine(idx: number) {
    const line = note.lines[idx]
    if (!line) return
    setEditingIdx(idx)
    if (line.material_stock_lot_id != null) {
      setAddKind('material_lot')
      setAddTargetId(String(line.material_stock_lot_id))
    } else if (line.material_stock_item_id != null) {
      setAddKind('remnant')
      setAddTargetId(String(line.material_stock_item_id))
    } else if (line.stock_item_id != null) {
      setAddKind('stock_item')
      setAddTargetId(String(line.stock_item_id))
    } else {
      setAddKind('material_lot')
      setAddTargetId('')
    }
    setAddQty(String(line.qty_issued))
    setAddNotes(line.notes ?? '')
    setAddErr('')
    setAddOpen(true)
  }

  async function submitAddLine() {
    const targetId = Number(addTargetId)
    const qty = Number(addQty)
    if (!Number.isFinite(targetId) || targetId <= 0) {
      setAddErr('Оберіть джерело зі складу.')
      return
    }
    if (!Number.isFinite(qty) || qty <= 0) {
      setAddErr('К-сть має бути > 0.')
      return
    }
    const newLine: MaterialIssueLineIn = {
      qty_issued: qty,
      material_stock_lot_id: addKind === 'material_lot' ? targetId : null,
      material_stock_item_id: addKind === 'remnant' ? targetId : null,
      stock_item_id: addKind === 'stock_item' ? targetId : null,
      lot_substituted: false,
      substitution_reason: '',
      notes: addNotes,
    }
    const wired = wireLines(note.lines)
    const nextLines: MaterialIssueLineIn[] =
      editingIdx != null
        ? wired.map((l, i) => (i === editingIdx ? newLine : l))
        : [...wired, newLine]
    flushSync(() => {
      setAddErr('')
      setAddOpen(false)
    })
    try {
      await updateMut.mutateAsync({
        materialIssueId,
        data: { lines: nextLines } as never,
      })
      setEditingIdx(null)
    } catch (err) {
      setAddErr(formatApiError(err))
      setAddOpen(true)
    }
  }

  async function removeLine(idx: number) {
    const lines = wireLines(note.lines)
    lines.splice(idx, 1)
    await patch({ lines })
  }

  return (
    <>
      <DocEditorShell
        docId={docId}
        status={status}
        codeBadge="MIN · РОЗХІДНИЙ ОРДЕР"
        backLabel={messages.materialIssues.title}
        backTo={{ to: '/material-issues/' }}
        subline={[
          { label: 'Проєкт', value: project?.code ?? '—', mono: !!project },
          {
            label: 'Одержувач',
            value:
              recipient?.full_name ||
              (recipient ? `${recipient.last_name} ${recipient.first_name}`.trim() : '—'),
          },
          { label: 'Дата', value: formatDate(new Date(note.issue_date)), mono: true },
          ...(note.posted_at
            ? [{ label: 'Проведено', value: formatDate(new Date(note.posted_at)), mono: true }]
            : []),
        ]}
        statusRail={{
          unsaved: false,
          canPost,
          onSaveDraft: undefined,
          onPost: readonly ? undefined : handlePost,
          onUnpost: readonly ? handleUnpost : undefined,
          onDelete: !readonly ? handleDelete : undefined,
          printLabel: 'Друк НВ',
          isPending: {
            saveDraft: updateMut.isPending,
            post: postMut.isPending,
            unpost: unpostMut.isPending,
            delete: deleteMut.isPending,
          },
        }}
      >
        <div className="flex flex-col gap-3">
          {readonly && (
            <DocBanner kind="info" icon={Info} message="Документ проведено — поля read-only." />
          )}

          <DocSection
            title="Шапка"
            icon={FileText}
            collapsible
            defaultCollapsed={readonly}
            hint={readonly ? 'read-only — документ проведено' : 'Заповніть, щоб провести видачу'}
          >
            <div className="grid grid-cols-3 gap-3 p-3.5">
              <DocField label="Проєкт" required>
                <Select
                  value={note.project_id != null ? String(note.project_id) : ''}
                  onValueChange={(v) =>
                    patch({
                      project_id: v ? Number(v) : null,
                      // Якщо WO був з іншого проєкту — clear його
                      work_order_id: wo && wo.project_id !== Number(v) ? null : note.work_order_id,
                    })
                  }
                  disabled={readonly}
                >
                  <SelectTrigger size="sm" className="w-full">
                    <SelectValue placeholder="Оберіть проєкт…" />
                  </SelectTrigger>
                  <SelectContent>
                    {projects.map((p) => (
                      <SelectItem key={p.id} value={String(p.id)}>
                        <span className="inline-flex items-baseline gap-2">
                          <span className="font-mono text-xs font-semibold text-accent">
                            {p.code}
                          </span>
                          <span className="text-xs text-text-secondary">{p.name}</span>
                        </span>
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </DocField>

              <DocField
                label="Наряд на роботу порізки довгомірів"
                hint="Опційно — для видач без наряду на роботу порізки довгомірів"
                error={
                  crossErr ? 'Наряд на роботу порізки довгомірів з іншого проєкту · 409' : undefined
                }
              >
                <Select
                  value={note.work_order_id != null ? String(note.work_order_id) : '__null__'}
                  onValueChange={(v) =>
                    patch({ work_order_id: v === '__null__' ? null : Number(v) })
                  }
                  disabled={readonly || note.project_id == null}
                >
                  <SelectTrigger size="sm" className="w-full">
                    <SelectValue
                      placeholder={
                        note.project_id == null
                          ? 'Спершу оберіть проєкт'
                          : 'Без наряду на роботу порізки довгомірів'
                      }
                    />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="__null__">
                      <span className="text-xs italic text-text-muted">
                        Без наряду на роботу порізки довгомірів
                      </span>
                    </SelectItem>
                    {woOptions.map((w) => (
                      <SelectItem key={w.id} value={String(w.id)}>
                        <span className="font-mono text-xs font-semibold text-accent">
                          {w.number}
                        </span>
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </DocField>

              <DocField label="Дата видачі">
                <DateField
                  value={note.issue_date}
                  disabled={readonly}
                  onCommit={(v) => patch({ issue_date: v })}
                />
              </DocField>

              <DocField
                label={messages.materialIssues.fields.sourceWarehouse}
                required
                hint={messages.materialIssues.fields.sourceWarehouseHint}
              >
                <SourceWarehouseSelect
                  value={note.source_warehouse_id}
                  onChange={(v) => patch({ source_warehouse_id: v })}
                  disabled={readonly}
                />
              </DocField>

              <DocField label="Комірник (видає)">
                <Select
                  value={note.storekeeper_id != null ? String(note.storekeeper_id) : ''}
                  onValueChange={(v) => patch({ storekeeper_id: Number(v) })}
                  disabled={readonly}
                >
                  <SelectTrigger size="sm" className="w-full">
                    <SelectValue placeholder="Оберіть комірника…" />
                  </SelectTrigger>
                  <SelectContent>
                    {users.map((u) => (
                      <SelectItem key={u.id} value={String(u.id)}>
                        <span className="inline-flex items-baseline gap-2">
                          <span className="font-mono text-xs text-text-secondary">{u.tab_no}</span>
                          <span className="text-xs">
                            {u.full_name || `${u.last_name} ${u.first_name}`.trim()}
                          </span>
                        </span>
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </DocField>

              <DocField label="Одержувач" required hint="Виконавець або майстер у цеху">
                <Select
                  value={note.recipient_id != null ? String(note.recipient_id) : ''}
                  onValueChange={(v) => patch({ recipient_id: Number(v) })}
                  disabled={readonly}
                >
                  <SelectTrigger size="sm" className="w-full">
                    <SelectValue placeholder="Оберіть одержувача…" />
                  </SelectTrigger>
                  <SelectContent>
                    {users.map((u) => (
                      <SelectItem key={u.id} value={String(u.id)}>
                        <span className="inline-flex items-baseline gap-2">
                          <span className="font-mono text-xs text-text-secondary">{u.tab_no}</span>
                          <span className="text-xs">
                            {u.full_name || `${u.last_name} ${u.first_name}`.trim()}
                          </span>
                        </span>
                      </SelectItem>
                    ))}
                  </SelectContent>
                </Select>
              </DocField>

              <DocField label="Примітки">
                <TextField
                  value={note.notes ?? ''}
                  placeholder="Опціонально"
                  disabled={readonly}
                  onCommit={(v) => patch({ notes: v })}
                />
              </DocField>
            </div>
            {storekeeper && (
              <div className="border-t border-border-light px-3.5 py-2 text-[10.5px] text-text-muted">
                Документ створив:{' '}
                <span className="font-mono text-text-secondary">{storekeeper.tab_no}</span>
              </div>
            )}
          </DocSection>

          <DocSection
            title="Позиції видачі"
            icon={PackageCheck}
            hint={`${lineCount} ${lineCount === 1 ? 'позиція' : 'позицій'} · списується зі складу при проведенні (WAREHOUSE OUT)`}
            right={
              !readonly && lineCount > 0 ? (
                <Button type="button" variant="ghost" size="sm" onClick={openAddLine}>
                  <Plus aria-hidden className="size-3" /> Додати позицію
                </Button>
              ) : null
            }
          >
            {lineCount === 0 ? (
              <DocLinesEmpty
                icon={Layers}
                title="Позицій ще немає"
                body="Додайте матеріал, обрізок, деталь або вузол зі складу."
                ctaLabel="Додати першу позицію"
                disabled={readonly}
                onAdd={openAddLine}
              />
            ) : (
              <DocLineTable>
                <DocLineTableHead columns={LINE_COLUMNS} hasActions={!readonly} />
                <tbody>
                  {note.lines.map((line, idx) => {
                    const f = extractLineFields(line)
                    return (
                      <tr key={line.id} className="border-t border-border-light">
                        <td className="px-3 py-2 font-mono text-[11px] text-text-muted">
                          {String(idx + 1).padStart(2, '0')}
                        </td>
                        <td className="px-3 py-2 text-xs text-text-primary">{f.name}</td>
                        <td className="px-3 py-2 text-right font-mono text-xs">
                          {f.lengthMm != null ? (
                            `${f.lengthMm} мм`
                          ) : (
                            <span className="italic text-text-muted">—</span>
                          )}
                        </td>
                        <td className="px-3 py-2 text-right font-mono text-xs">
                          {line.qty_issued}
                        </td>
                        <td className="px-3 py-2 text-xs text-text-secondary">шт</td>
                        <td className="px-3 py-2 font-mono text-xs text-text-secondary">
                          {line.warehouse_code ?? (
                            <span className="not-italic text-text-muted">—</span>
                          )}
                        </td>
                        <td className="px-3 py-2 font-mono text-[11px] text-text-secondary">
                          {f.marker}
                        </td>
                        {!readonly && (
                          <td className="px-3 py-2 text-center">
                            <div className="inline-flex items-center gap-2">
                              <button
                                type="button"
                                onClick={() => openEditLine(idx)}
                                className="text-text-muted hover:text-text-primary"
                                aria-label="Редагувати позицію"
                              >
                                <Pencil className="size-3" aria-hidden />
                              </button>
                              <button
                                type="button"
                                onClick={() => removeLine(idx)}
                                className="text-text-muted hover:text-destructive"
                                aria-label="Видалити позицію"
                              >
                                <Trash2 className="size-3" aria-hidden />
                              </button>
                            </div>
                          </td>
                        )}
                      </tr>
                    )
                  })}
                </tbody>
              </DocLineTable>
            )}
          </DocSection>
        </div>
      </DocEditorShell>

      <Dialog
        open={addOpen}
        onOpenChange={(next) => {
          setAddOpen(next)
          if (!next) setEditingIdx(null)
        }}
      >
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>
              {editingIdx != null ? 'Редагувати позицію видачі' : 'Додати позицію видачі'}
            </DialogTitle>
            <DialogDescription>
              {note.project_id == null
                ? 'Спочатку оберіть проєкт — без нього немає складу для видачі.'
                : 'Оберіть тип джерела, потім конкретну позицію зі складу.'}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <div className="space-y-1">
              <Label htmlFor="min-line-kind">Тип джерела</Label>
              <Select
                value={addKind}
                onValueChange={(v) => {
                  setAddKind(v as 'material_lot' | 'remnant' | 'stock_item')
                  setAddTargetId('')
                }}
              >
                <SelectTrigger id="min-line-kind" size="sm" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="material_lot">Лот матеріалу (raw)</SelectItem>
                  <SelectItem value="remnant">Обрізок (MSI)</SelectItem>
                  <SelectItem value="stock_item">Деталь / вузол (StockLot)</SelectItem>
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="min-line-target">
                {addKind === 'material_lot' && 'Лот матеріалу'}
                {addKind === 'remnant' && 'Обрізок'}
                {addKind === 'stock_item' && 'Stock lot (деталь / вузол)'}
              </Label>
              <Select
                value={addTargetId}
                onValueChange={(v) => setAddTargetId(v)}
                disabled={note.project_id == null}
              >
                <SelectTrigger id="min-line-target" size="sm" className="w-full">
                  <SelectValue
                    placeholder={
                      note.project_id == null
                        ? 'Спочатку оберіть проєкт'
                        : addKind === 'material_lot'
                          ? lots.length === 0
                            ? 'На складі немає лотів'
                            : 'Оберіть лот…'
                          : addKind === 'remnant'
                            ? msis.length === 0
                              ? 'Обрізків немає'
                              : 'Оберіть обрізок…'
                            : stockLots.length === 0
                              ? 'StockLots немає'
                              : 'Оберіть лот…'
                    }
                  />
                </SelectTrigger>
                <SelectContent>
                  {addKind === 'material_lot' &&
                    lots.map((l) => (
                      <SelectItem key={l.id} value={String(l.id)}>
                        #{l.id} · L={l.length_mm} мм · {l.quantity} шт
                      </SelectItem>
                    ))}
                  {addKind === 'remnant' &&
                    msis.map((m) => (
                      <SelectItem key={m.id} value={String(m.id)}>
                        MSI#{m.id} · L={m.length_mm} мм
                      </SelectItem>
                    ))}
                  {addKind === 'stock_item' &&
                    stockLots.map((s) => (
                      <SelectItem key={s.id} value={String(s.id)}>
                        #{s.id} · {s.item_kind} · {s.quantity} шт
                      </SelectItem>
                    ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="min-line-qty">К-сть до видачі</Label>
              <Input
                id="min-line-qty"
                inputMode="numeric"
                value={addQty}
                onChange={(e) => setAddQty(e.target.value)}
                placeholder="1"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="min-line-notes">Нотатки</Label>
              <Input
                id="min-line-notes"
                value={addNotes}
                onChange={(e) => setAddNotes(e.target.value)}
                placeholder="Опціонально"
              />
            </div>
            {addErr && (
              <p className="text-xs text-destructive" role="alert">
                {addErr}
              </p>
            )}
          </div>
          <DialogFooter>
            <Button
              type="button"
              variant="ghost"
              onClick={() => {
                setAddOpen(false)
                setEditingIdx(null)
              }}
            >
              Скасувати
            </Button>
            <Button
              type="button"
              onClick={() => void submitAddLine()}
              disabled={updateMut.isPending || note.project_id == null}
            >
              {editingIdx != null ? 'Зберегти' : 'Додати'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}

function wireLines(
  lines: ReadonlyArray<{
    qty_issued: number
    material_stock_lot_id: number | null
    material_stock_item_id: number | null
    stock_item_id: number | null
    lot_substituted: boolean
    substitution_reason: string
    notes: string
  }>,
): MaterialIssueLineIn[] {
  return lines.map((l) => ({
    qty_issued: l.qty_issued,
    material_stock_lot_id: l.material_stock_lot_id,
    material_stock_item_id: l.material_stock_item_id,
    stock_item_id: l.stock_item_id,
    lot_substituted: l.lot_substituted,
    substitution_reason: l.substitution_reason,
    notes: l.notes,
  }))
}

/** Inline-edit text field — commits on blur if value changed. */
function TextField({
  value,
  onCommit,
  placeholder,
  disabled,
}: {
  value: string
  onCommit: (next: string) => void
  placeholder?: string
  disabled?: boolean
}) {
  const [local, setLocal] = useState(value)
  return (
    <Input
      value={local}
      onChange={(e) => setLocal(e.target.value)}
      onBlur={() => {
        if (local !== value) onCommit(local)
      }}
      placeholder={placeholder}
      disabled={disabled}
    />
  )
}

function DateField({
  value,
  onCommit,
  disabled,
}: {
  value: string
  onCommit: (next: string) => void
  disabled?: boolean
}) {
  const [local, setLocal] = useState(value)
  return (
    <Input
      type="date"
      value={local}
      onChange={(e) => setLocal(e.target.value)}
      onBlur={() => {
        if (local !== value) onCommit(local)
      }}
      disabled={disabled}
    />
  )
}
