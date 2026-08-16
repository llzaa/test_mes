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
import { PickerShell } from '@/features/bom/components/pickers/picker-shell'
import {
  projectAssembliesQuery,
  projectMaterialsQuery,
  projectPartsQuery,
} from '@/features/bom/queries/bom-query'
import { projectsListQuery } from '@/features/projects/queries/projects-query'
import { usersListQuery } from '@/features/references/users/users-query'
import { DestinationWarehouseSelect } from '@/features/references/warehouses/components/destination-warehouse-select'
import { warehousesListQuery } from '@/features/references/warehouses/queries/warehouse-query'
import { workOrdersListQuery } from '@/features/work-orders/queries/work-orders-list-query'
import { formatApiError } from '@/lib/api/error'
import type { GoodsReceiptLineIn } from '@/lib/api/generated/types.ts/goodsReceiptLineIn'
import { formatDate } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { useQuery, useSuspenseQuery } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { FileText, Info, PackageCheck, Plus, Trash2, Truck } from 'lucide-react'
import { useMemo, useState } from 'react'
import { flushSync } from 'react-dom'
import { toast } from 'sonner'
import {
  useDeleteGoodsReceipt,
  usePostGoodsReceipt,
  useUnpostGoodsReceipt,
  useUpdateGoodsReceipt,
} from '../mutations/use-goods-receipt-mutations'
import { goodsReceiptDetailQuery } from '../queries/goods-receipt-queries'

interface GoodsReceiptEditorPageProps {
  goodsReceiptId: number
}

const LINE_COLUMNS = [
  { key: 'idx', label: messages.goodsReceipts.lineColumns.number },
  { key: 'partName', label: messages.goodsReceipts.lineColumns.partName },
  { key: 'partCode', label: messages.goodsReceipts.lineColumns.partCode },
  { key: 'qty', label: messages.goodsReceipts.lineColumns.qty, align: 'right' as const },
  { key: 'unit', label: messages.goodsReceipts.lineColumns.unit },
  { key: 'warehouse', label: messages.goodsReceipts.lineColumns.warehouse },
]

/**
 * GR editor — mockup parity (Phase 13).
 *
 * Mockup: `MES Design System/ui_kits/mes-app/screens/documents/GoodsReceipts.jsx`.
 * 3-col header (project / WO / date | storekeeper / notes span=2) з inline
 * PATCH на blur через `useUpdateGoodsReceipt`. Lines empty-state — DocLinesEmpty.
 */
export function GoodsReceiptEditorPage({ goodsReceiptId }: GoodsReceiptEditorPageProps) {
  const navigate = useNavigate()
  const { data: receipt } = useSuspenseQuery(goodsReceiptDetailQuery(goodsReceiptId))
  const { data: projects } = useSuspenseQuery(projectsListQuery())
  const { data: users } = useSuspenseQuery(usersListQuery())
  const { data: warehouses } = useSuspenseQuery(warehousesListQuery())
  const { data: woPage } = useSuspenseQuery(workOrdersListQuery({ limit: 500, offset: 0 }))

  const status = (receipt.status as 'draft' | 'posted') ?? 'draft'
  const readonly = status === 'posted'

  const update = useUpdateGoodsReceipt()
  const postMut = usePostGoodsReceipt()
  const unpostMut = useUnpostGoodsReceipt()
  const deleteMut = useDeleteGoodsReceipt()

  const project = projects.find((p) => p.id === receipt.project_id)
  const wo =
    receipt.work_order_id != null ? woPage.items.find((w) => w.id === receipt.work_order_id) : null
  const storekeeper = users.find((u) => u.id === receipt.storekeeper_id)
  const destinationWarehouse = warehouses.find((w) => w.id === receipt.destination_warehouse_id)

  const docId = receipt.number
  const lineCount = receipt.lines.length
  const crossErr = wo != null && receipt.project_id != null && wo.project_id !== receipt.project_id
  const canPost =
    receipt.project_id != null &&
    receipt.destination_warehouse_id != null &&
    !crossErr &&
    lineCount > 0

  const woOptions = useMemo(
    () =>
      receipt.project_id == null
        ? []
        : woPage.items.filter((w) => w.project_id === receipt.project_id),
    [receipt.project_id, woPage.items],
  )

  async function patch(payload: Partial<Record<string, unknown>>) {
    try {
      await update.mutateAsync({ id: goodsReceiptId, payload: payload as never })
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  async function handlePost() {
    try {
      await postMut.mutateAsync(goodsReceiptId)
      toast.success(`${docId} проведено`)
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  async function handleUnpost() {
    try {
      await unpostMut.mutateAsync(goodsReceiptId)
      toast.success(`${docId} розпроведено`)
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  async function handleDelete() {
    try {
      await deleteMut.mutateAsync(goodsReceiptId)
      toast.success(`Чернетку ${docId} видалено`)
      navigate({ to: '/goods-receipts/' })
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  const [addOpen, setAddOpen] = useState(false)
  const [addKind, setAddKind] = useState<'material' | 'part' | 'assembly'>('material')
  const [addMaterialId, setAddMaterialId] = useState<string>('')
  const [addPartId, setAddPartId] = useState<string>('')
  const [addAssemblyId, setAddAssemblyId] = useState<string>('')
  const [addQty, setAddQty] = useState<string>('1')
  const [addLength, setAddLength] = useState<string>('')
  const [addWeight, setAddWeight] = useState<string>('')
  const [addIsRemnant, setAddIsRemnant] = useState<boolean>(false)
  const [addNotes, setAddNotes] = useState<string>('')
  const [addErr, setAddErr] = useState<string>('')
  // Bulk-вибір для деталей/вузлів: id → кількість (string для UX порожнього поля).
  const [bulkSel, setBulkSel] = useState<Map<number, string>>(new Map())

  const { data: materials = [] } = useQuery({
    ...projectMaterialsQuery(receipt.project_id ?? 0),
    enabled: receipt.project_id != null,
  })
  const { data: parts = [] } = useQuery({
    ...projectPartsQuery(receipt.project_id ?? 0),
    enabled: receipt.project_id != null,
  })
  const { data: assemblies = [] } = useQuery({
    ...projectAssembliesQuery(receipt.project_id ?? 0),
    enabled: receipt.project_id != null,
  })
  const materialById = useMemo(() => new Map(materials.map((m) => [m.id, m])), [materials])
  const partById = useMemo(() => new Map(parts.map((p) => [p.id, p])), [parts])
  const assemblyById = useMemo(() => new Map(assemblies.map((a) => [a.id, a])), [assemblies])

  // Пошук у пікерах позиції прийому (клієнтський фільтр по code + name).
  const [addSearch, setAddSearch] = useState('')
  const filteredMaterials = useMemo(() => {
    const q = addSearch.trim().toLowerCase()
    if (!q) return materials
    return materials.filter(
      (m) => m.code.toLowerCase().includes(q) || m.name.toLowerCase().includes(q),
    )
  }, [materials, addSearch])
  const filteredParts = useMemo(() => {
    const q = addSearch.trim().toLowerCase()
    if (!q) return parts
    return parts.filter((p) => p.code.toLowerCase().includes(q) || p.name.toLowerCase().includes(q))
  }, [parts, addSearch])
  const filteredAssemblies = useMemo(() => {
    const q = addSearch.trim().toLowerCase()
    if (!q) return assemblies
    return assemblies.filter(
      (a) => a.code.toLowerCase().includes(q) || a.name.toLowerCase().includes(q),
    )
  }, [assemblies, addSearch])

  function extractGrLineFields(line: {
    material_id: number | null
    part_id: number | null
    assembly_id: number | null
  }): { name: string; code: string } {
    if (line.part_id != null) {
      const p = partById.get(line.part_id)
      return { name: p?.name ?? `Деталь #${line.part_id}`, code: p?.code ?? `P#${line.part_id}` }
    }
    if (line.assembly_id != null) {
      const a = assemblyById.get(line.assembly_id)
      return {
        name: a?.name ?? `Вузол #${line.assembly_id}`,
        code: a?.code ?? `A#${line.assembly_id}`,
      }
    }
    if (line.material_id != null) {
      const m = materialById.get(line.material_id)
      return {
        name: m?.name ?? `Матеріал #${line.material_id}`,
        code: m?.code ?? `M#${line.material_id}`,
      }
    }
    return { name: '—', code: '—' }
  }

  function openAddLine() {
    setAddKind('material')
    setAddMaterialId('')
    setAddPartId('')
    setAddAssemblyId('')
    setAddQty('1')
    setAddLength('')
    setAddWeight('')
    setAddIsRemnant(false)
    setAddNotes('')
    setAddErr('')
    setBulkSel(new Map())
    setAddSearch('')
    setAddOpen(true)
  }

  function toggleBulk(id: number, on: boolean) {
    setBulkSel((prev) => {
      const next = new Map(prev)
      if (on) {
        if (!next.has(id)) next.set(id, '1')
      } else {
        next.delete(id)
      }
      return next
    })
  }

  function setBulkQty(id: number, raw: string) {
    setBulkSel((prev) => {
      if (!prev.has(id)) return prev
      const next = new Map(prev)
      next.set(id, raw)
      return next
    })
  }

  async function submitBulkAddLines() {
    if (bulkSel.size === 0) {
      setAddErr('Оберіть хоча б одну позицію.')
      return
    }
    const entries = [...bulkSel.entries()]
    for (const [, raw] of entries) {
      const q = Number(raw)
      if (!Number.isFinite(q) || q <= 0) {
        setAddErr('Кількість у кожній обраній позиції має бути > 0.')
        return
      }
    }
    const newLines: GoodsReceiptLineIn[] = entries.map(([id, raw]) => ({
      qty: Number(raw),
      material_id: null,
      part_id: addKind === 'part' ? id : null,
      assembly_id: addKind === 'assembly' ? id : null,
      length_mm: null,
      width_mm: null,
      height_mm: null,
      weight_kg: null,
      is_remnant: false,
      notes: '',
    }))
    flushSync(() => {
      setAddErr('')
      setAddOpen(false)
    })
    try {
      await update.mutateAsync({
        id: goodsReceiptId,
        payload: { lines: [...wireLines(receipt.lines), ...newLines] } as never,
      })
    } catch (err) {
      setAddErr(formatApiError(err))
      setAddOpen(true)
    }
  }

  async function submitAddLine() {
    const qty = Number(addQty)
    if (!Number.isFinite(qty) || qty <= 0) {
      setAddErr('К-сть має бути > 0.')
      return
    }
    const newLine: GoodsReceiptLineIn = {
      qty,
      material_id: addKind === 'material' ? Number(addMaterialId) || null : null,
      part_id: addKind === 'part' ? Number(addPartId) || null : null,
      assembly_id: addKind === 'assembly' ? Number(addAssemblyId) || null : null,
      length_mm: addLength.trim() ? Number(addLength) : null,
      width_mm: null,
      height_mm: null,
      weight_kg: addWeight.trim() ? addWeight : null,
      is_remnant: addKind === 'material' ? addIsRemnant : false,
      notes: addNotes,
    }
    if (addKind === 'material' && newLine.material_id == null) {
      setAddErr('Оберіть матеріал з каталогу.')
      return
    }
    if (addKind === 'material' && newLine.length_mm == null) {
      setAddErr("Для матеріалу обов'язкова довжина (мм).")
      return
    }
    if (addKind === 'part' && newLine.part_id == null) {
      setAddErr('Оберіть деталь.')
      return
    }
    if (addKind === 'assembly' && newLine.assembly_id == null) {
      setAddErr('Оберіть вузол.')
      return
    }
    flushSync(() => {
      setAddErr('')
      setAddOpen(false)
    })
    try {
      await update.mutateAsync({
        id: goodsReceiptId,
        payload: { lines: [...wireLines(receipt.lines), newLine] } as never,
      })
    } catch (err) {
      setAddErr(formatApiError(err))
      setAddOpen(true)
    }
  }

  async function removeLine(idx: number) {
    const lines = wireLines(receipt.lines)
    lines.splice(idx, 1)
    await patch({ lines })
  }

  return (
    <DocEditorShell
      docId={docId}
      status={status}
      codeBadge="GR · ПРИХІДНИЙ ОРДЕР"
      backLabel={messages.goodsReceipts.title}
      backTo={{ to: '/goods-receipts/' }}
      subline={[
        { label: 'Проєкт', value: project?.code ?? '—', mono: !!project },
        {
          label: 'Склад',
          value: destinationWarehouse?.code ?? 'Не обрано',
          mono: !!destinationWarehouse,
        },
        {
          label: 'Прийняв',
          value:
            storekeeper?.full_name ||
            (storekeeper ? `${storekeeper.last_name} ${storekeeper.first_name}`.trim() : '—'),
        },
        { label: 'Дата', value: formatDate(new Date(receipt.receipt_date)), mono: true },
        ...(receipt.posted_at
          ? [{ label: 'Проведено', value: formatDate(new Date(receipt.posted_at)), mono: true }]
          : []),
      ]}
      statusRail={{
        unsaved: false,
        canPost,
        onSaveDraft: undefined,
        onPost: readonly ? undefined : handlePost,
        onUnpost: readonly ? handleUnpost : undefined,
        onDelete: status === 'draft' ? handleDelete : undefined,
        printLabel: 'Друк ПЦ',
        isPending: {
          saveDraft: update.isPending,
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
          hint={readonly ? 'read-only — документ проведено' : 'Заповніть, щоб провести прийом'}
        >
          <div className="grid grid-cols-3 gap-3 p-3.5">
            <DocField label="Проєкт" required>
              <Select
                value={receipt.project_id != null ? String(receipt.project_id) : ''}
                onValueChange={(v) =>
                  patch({
                    project_id: v ? Number(v) : null,
                    work_order_id: wo && wo.project_id !== Number(v) ? null : receipt.work_order_id,
                    work_order_clear: !!(wo && wo.project_id !== Number(v)),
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
              hint="Опційно — прийом може існувати без наряду на роботу порізки довгомірів"
              error={
                crossErr ? 'Наряд на роботу порізки довгомірів з іншого проєкту · 409' : undefined
              }
            >
              <Select
                value={receipt.work_order_id != null ? String(receipt.work_order_id) : '__null__'}
                onValueChange={(v) =>
                  patch({
                    work_order_id: v === '__null__' ? null : Number(v),
                    work_order_clear: v === '__null__',
                  })
                }
                disabled={readonly || receipt.project_id == null}
              >
                <SelectTrigger size="sm" className="w-full">
                  <SelectValue
                    placeholder={
                      receipt.project_id == null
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

            <DocField label="Дата прийому">
              <DateField
                value={receipt.receipt_date}
                disabled={readonly}
                onCommit={(v) => patch({ receipt_date: v })}
              />
            </DocField>

            <DocField label="Комірник (приймає)">
              <Select
                value={receipt.storekeeper_id != null ? String(receipt.storekeeper_id) : ''}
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

            <DocField label="Склад призначення" required hint="Куди прийшов прихід">
              <DestinationWarehouseSelect
                value={receipt.destination_warehouse_id ?? null}
                onChange={(v) => patch({ destination_warehouse_id: v })}
                disabled={readonly}
              />
            </DocField>

            <DocField label="Примітки" span={2}>
              <TextField
                value={receipt.notes ?? ''}
                placeholder="Опціонально"
                disabled={readonly}
                onCommit={(v) => patch({ notes: v })}
              />
            </DocField>
          </div>
        </DocSection>

        <DocSection
          title="Позиції прийому"
          icon={Truck}
          hint={`${lineCount} ${lineCount === 1 ? 'позиція' : 'позицій'} · додається на склад при проведенні (WAREHOUSE IN)`}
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
              icon={PackageCheck}
              title="Позицій ще немає"
              body="Додайте деталь, вузол або обрізок матеріалу, що повертається на склад."
              ctaLabel="Додати першу позицію"
              disabled={readonly}
              onAdd={openAddLine}
            />
          ) : (
            <DocLineTable>
              <DocLineTableHead columns={LINE_COLUMNS} hasActions={!readonly} />
              <tbody>
                {receipt.lines.map((line, idx) => {
                  const f = extractGrLineFields(line)
                  return (
                    <tr key={line.id} className="border-t border-border-light">
                      <td className="px-3 py-2 font-mono text-[11px] text-text-muted">
                        {String(idx + 1).padStart(2, '0')}
                      </td>
                      <td className="px-3 py-2 text-xs text-text-primary">{f.name}</td>
                      <td className="px-3 py-2 font-mono text-[11px] text-text-secondary">
                        {f.code}
                      </td>
                      <td className="px-3 py-2 text-right font-mono text-xs">{line.qty}</td>
                      <td className="px-3 py-2 text-xs text-text-secondary">шт</td>
                      <td className="px-3 py-2 text-xs text-text-secondary">Склад</td>
                      {!readonly && (
                        <td className="px-3 py-2 text-center">
                          <button
                            type="button"
                            onClick={() => removeLine(idx)}
                            className="text-text-muted hover:text-destructive"
                            aria-label="Видалити позицію"
                          >
                            <Trash2 className="size-3" aria-hidden />
                          </button>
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

      <Dialog open={addOpen} onOpenChange={setAddOpen}>
        <DialogContent className="max-w-lg">
          <DialogHeader>
            <DialogTitle>Додати позиції прийому</DialogTitle>
            <DialogDescription>
              {receipt.project_id == null
                ? 'Спочатку оберіть проєкт у шапці — без нього не можна знайти позиції.'
                : addKind === 'material'
                  ? 'Оберіть матеріал, вкажіть кількість і довжину.'
                  : 'Позначте потрібні позиції й вкажіть кількість — додасться все одразу.'}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <div className="space-y-1">
              <Label htmlFor="gr-line-kind">Тип</Label>
              <Select
                value={addKind}
                onValueChange={(v) => {
                  setAddKind(v as 'material' | 'part' | 'assembly')
                  setAddSearch('')
                  setBulkSel(new Map())
                }}
              >
                <SelectTrigger id="gr-line-kind" size="sm" className="w-full">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="material">Матеріал</SelectItem>
                  <SelectItem value="part">Деталь</SelectItem>
                  <SelectItem value="assembly">Вузол</SelectItem>
                </SelectContent>
              </Select>
            </div>
            {addKind === 'material' && (
              <>
                <div className="space-y-1">
                  <Label htmlFor="gr-line-material">Матеріал</Label>
                  <PickerShell
                    id="gr-line-material"
                    value={addMaterialId ? Number(addMaterialId) : null}
                    onChange={(id) => setAddMaterialId(id == null ? '' : String(id))}
                    items={filteredMaterials}
                    toId={(m) => m.id}
                    toLabel={(m) => `${m.code} · ${m.name}`}
                    search={addSearch}
                    onSearchChange={setAddSearch}
                    placeholder={
                      materials.length === 0 ? 'У каталозі немає матеріалу' : 'Оберіть матеріал…'
                    }
                    emptyMessage="Не знайдено"
                  />
                </div>
                <div className="grid grid-cols-2 gap-3">
                  <div className="space-y-1">
                    <Label htmlFor="gr-line-qty">К-сть</Label>
                    <Input
                      id="gr-line-qty"
                      inputMode="numeric"
                      value={addQty}
                      onChange={(e) => setAddQty(e.target.value)}
                      placeholder="1"
                    />
                  </div>
                  <div className="space-y-1">
                    <Label htmlFor="gr-line-length">L, мм</Label>
                    <Input
                      id="gr-line-length"
                      inputMode="numeric"
                      value={addLength}
                      onChange={(e) => setAddLength(e.target.value)}
                      placeholder="6000"
                    />
                  </div>
                </div>
                <div className="space-y-1">
                  <Label htmlFor="gr-line-weight">Вага, кг</Label>
                  <Input
                    id="gr-line-weight"
                    inputMode="decimal"
                    value={addWeight}
                    onChange={(e) => setAddWeight(e.target.value)}
                    placeholder="—"
                  />
                </div>
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={addIsRemnant}
                    onChange={(e) => setAddIsRemnant(e.target.checked)}
                  />
                  Обрізок (новий MSI замість merge у MaterialStockLot)
                </label>
                <div className="space-y-1">
                  <Label htmlFor="gr-line-notes">Нотатки</Label>
                  <Input
                    id="gr-line-notes"
                    value={addNotes}
                    onChange={(e) => setAddNotes(e.target.value)}
                    placeholder="Опціонально"
                  />
                </div>
              </>
            )}
            {(addKind === 'part' || addKind === 'assembly') &&
              (receipt.project_id == null ? (
                <p className="text-xs text-text-muted">
                  Спочатку оберіть проєкт у шапці — без нього не можна знайти позиції.
                </p>
              ) : (
                <div className="space-y-1.5">
                  <div className="flex items-center justify-between">
                    <Label>{addKind === 'part' ? 'Деталі' : 'Вузли'}</Label>
                    <span className="text-[11px] text-text-muted">Обрано: {bulkSel.size}</span>
                  </div>
                  <Input
                    value={addSearch}
                    onChange={(e) => setAddSearch(e.target.value)}
                    placeholder="Пошук за кодом або назвою…"
                  />
                  <div className="max-h-72 divide-y divide-border-light overflow-y-auto rounded-md border border-border-light">
                    {(addKind === 'part' ? filteredParts : filteredAssemblies).map((item) => {
                      const checked = bulkSel.has(item.id)
                      return (
                        <div key={item.id} className="flex items-center gap-2 px-2 py-1.5">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={(e) => toggleBulk(item.id, e.target.checked)}
                            aria-label={`Обрати ${item.code}`}
                          />
                          <span className="flex-1 truncate text-xs">
                            <span className="font-mono text-[11px] text-text-secondary">
                              {item.code}
                            </span>{' '}
                            · {item.name}
                          </span>
                          <Input
                            className="w-16"
                            inputMode="numeric"
                            disabled={!checked}
                            value={checked ? (bulkSel.get(item.id) ?? '1') : ''}
                            placeholder="1"
                            onChange={(e) => setBulkQty(item.id, e.target.value)}
                            aria-label={`Кількість ${item.code}`}
                          />
                        </div>
                      )
                    })}
                    {(addKind === 'part' ? filteredParts : filteredAssemblies).length === 0 && (
                      <p className="px-2 py-3 text-center text-xs text-text-muted">
                        {(addKind === 'part' ? parts : assemblies).length === 0
                          ? `У проєкті немає ${addKind === 'part' ? 'деталей' : 'вузлів'}`
                          : 'Не знайдено'}
                      </p>
                    )}
                  </div>
                </div>
              ))}
            {addErr && (
              <p className="text-xs text-destructive" role="alert">
                {addErr}
              </p>
            )}
          </div>
          <DialogFooter>
            <Button type="button" variant="ghost" onClick={() => setAddOpen(false)}>
              Скасувати
            </Button>
            {addKind === 'material' ? (
              <Button
                type="button"
                onClick={() => void submitAddLine()}
                disabled={update.isPending}
              >
                Додати
              </Button>
            ) : (
              <Button
                type="button"
                onClick={() => void submitBulkAddLines()}
                disabled={update.isPending || bulkSel.size === 0}
              >
                Додати обрані ({bulkSel.size})
              </Button>
            )}
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </DocEditorShell>
  )
}

function wireLines(
  lines: ReadonlyArray<{
    qty: number
    material_id: number | null
    part_id: number | null
    assembly_id: number | null
    length_mm: number | null
    width_mm: number | null
    height_mm: number | null
    weight_kg: string | null
    is_remnant: boolean
    notes: string
  }>,
): GoodsReceiptLineIn[] {
  return lines.map((l) => ({
    qty: l.qty,
    material_id: l.material_id,
    part_id: l.part_id,
    assembly_id: l.assembly_id,
    length_mm: l.length_mm,
    width_mm: l.width_mm,
    height_mm: l.height_mm,
    weight_kg: l.weight_kg,
    is_remnant: l.is_remnant,
    notes: l.notes,
  }))
}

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
