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
import { projectsListQuery } from '@/features/projects/queries/projects-query'
import { usersListQuery } from '@/features/references/users/users-query'
import { taskLinesQuery } from '@/features/work-orders/queries/work-order-detail-query'
import { workOrdersListQuery } from '@/features/work-orders/queries/work-orders-list-query'
import { formatApiError } from '@/lib/api/error'
import { appsWarehouseApiCreateGoodsReceiptEmptyDraft } from '@/lib/api/generated/endpoints'
import type { ProductionReportLineIn } from '@/lib/api/generated/types.ts/productionReportLineIn'
import { formatDate } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { useMutation, useQuery, useQueryClient, useSuspenseQuery } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import {
  CheckCircle2,
  ClipboardList,
  FileText,
  Info,
  PackageCheck,
  Pencil,
  Plus,
  Trash2,
} from 'lucide-react'
import { useMemo, useState } from 'react'
import { flushSync } from 'react-dom'
import { toast } from 'sonner'
import {
  useDeleteProductionReport,
  usePostProductionReport,
  useUnpostProductionReport,
  useUpdateProductionReport,
} from '../mutations/use-production-report-mutations'
import { productionReportDetailQuery } from '../queries/production-report-queries'

interface ProductionReportEditorPageProps {
  productionReportId: number
}

const LINE_COLUMNS = [
  { key: 'idx', label: messages.productionReports.lineColumns.number },
  { key: 'partName', label: messages.productionReports.lineColumns.partName },
  { key: 'partCode', label: messages.productionReports.lineColumns.partCode },
  { key: 'qty', label: messages.productionReports.lineColumns.qty, align: 'right' as const },
  { key: 'unit', label: messages.productionReports.lineColumns.unit },
  { key: 'warehouse', label: messages.productionReports.lineColumns.warehouse },
]

/**
 * PR editor — mockup parity (Phase 13 / ADR-0003 Iter 2).
 * Створюється через `POST /api/production-reports/drafts/` (empty body),
 * editor PATCH-ить кожне поле на blur/change через `useUpdateProductionReport`.
 *
 * Mockup: `MES Design System/ui_kits/mes-app/screens/documents/ProductionReports.jsx`.
 */
export function ProductionReportEditorPage({
  productionReportId,
}: ProductionReportEditorPageProps) {
  const navigate = useNavigate()
  const { data: report } = useSuspenseQuery(productionReportDetailQuery(productionReportId))
  const { data: projects } = useSuspenseQuery(projectsListQuery())
  const { data: users } = useSuspenseQuery(usersListQuery())
  const { data: woPage } = useSuspenseQuery(workOrdersListQuery({ limit: 500, offset: 0 }))

  const status = (report.status as 'draft' | 'posted') ?? 'draft'
  const readonly = status === 'posted'

  const updateMut = useUpdateProductionReport()
  const postMut = usePostProductionReport()
  const unpostMut = useUnpostProductionReport()
  const deleteMut = useDeleteProductionReport()
  const queryClient = useQueryClient()

  const createGrFromPr = useMutation({
    mutationFn: () =>
      appsWarehouseApiCreateGoodsReceiptEmptyDraft({
        production_report_id: productionReportId,
        autofill_from_pr: true,
      }),
    onSuccess: (created) => {
      // Invalidate PR detail so `goods_receipt_id` оновлюється → кнопка disabled.
      void queryClient.invalidateQueries({
        queryKey: productionReportDetailQuery(productionReportId).queryKey,
      })
      const gr = created as unknown as { id: number; number?: string }
      toast.success(`Прихідний ордер ${gr.number ?? `#${gr.id}`} створено`, {
        duration: 10_000,
        action: {
          label: 'Перейти',
          onClick: () =>
            navigate({
              to: '/goods-receipts/$goodsReceiptId',
              params: { goodsReceiptId: String(gr.id) },
            } as never),
        },
      })
    },
    onError: (err) => {
      toast.error(formatApiError(err))
    },
  })

  const project = projects.find((p) => p.id === report.project_id)
  const wo =
    report.work_order_id != null ? woPage.items.find((w) => w.id === report.work_order_id) : null
  const author = users.find((u) => u.id === report.created_by_id)

  const docId = report.number
  const lineCount = report.lines.length
  const crossErr = wo != null && report.project_id != null && wo.project_id !== report.project_id
  const canPost = report.project_id != null && !crossErr && lineCount > 0

  const woOptions = useMemo(
    () =>
      report.project_id == null
        ? []
        : woPage.items.filter((w) => w.project_id === report.project_id),
    [report.project_id, woPage.items],
  )

  const totals = useMemo(
    () => ({
      produced: report.lines.reduce((s, l) => s + (l.produced_qty || 0), 0),
    }),
    [report.lines],
  )

  async function patch(payload: Partial<Record<string, unknown>>) {
    try {
      await updateMut.mutateAsync({ productionReportId, data: payload as never })
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  async function handlePost() {
    try {
      await postMut.mutateAsync({ productionReportId })
      toast.success(`${docId} проведено · ${totals.produced} готових`)
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  async function handleUnpost() {
    try {
      await unpostMut.mutateAsync({ productionReportId })
      toast.success(`${docId} розпроведено`)
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  async function handleDelete() {
    try {
      await deleteMut.mutateAsync({ productionReportId })
      toast.success(`Чернетку ${docId} видалено`)
      navigate({ to: '/production-reports/' })
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  const [addOpen, setAddOpen] = useState(false)
  const [addTaskLineId, setAddTaskLineId] = useState<string>('')
  const [addProducedQty, setAddProducedQty] = useState<string>('1')
  const [addNotes, setAddNotes] = useState<string>('')
  const [addErr, setAddErr] = useState<string>('')
  // `editIdx === null` → add-mode; число → edit-mode для рядка report.lines[editIdx].
  const [editIdx, setEditIdx] = useState<number | null>(null)

  const { data: taskLines = [] } = useQuery({
    ...taskLinesQuery(report.work_order_id ?? 0),
    enabled: report.work_order_id != null,
  })
  const taskLineById = useMemo(() => new Map(taskLines.map((tl) => [tl.id, tl])), [taskLines])
  function extractTaskLineFields(taskLineId: number): { name: string; code: string } {
    const tl = taskLineById.get(taskLineId)
    if (!tl) return { name: `Task #${taskLineId}`, code: `TL#${taskLineId}` }
    if (tl.part_code || tl.part_name) {
      return { name: tl.part_name ?? tl.part_code ?? '—', code: tl.part_code ?? `TL#${taskLineId}` }
    }
    if (tl.assembly_id != null) {
      return { name: `Вузол #${tl.assembly_id}`, code: `A#${tl.assembly_id}` }
    }
    return { name: `Task #${taskLineId}`, code: `TL#${taskLineId}` }
  }

  function openAddLine() {
    setEditIdx(null)
    setAddTaskLineId('')
    setAddProducedQty('1')
    setAddNotes('')
    setAddErr('')
    setAddOpen(true)
  }

  function openEditLine(idx: number) {
    const line = report.lines[idx]
    if (!line) return
    setEditIdx(idx)
    setAddTaskLineId(String(line.task_line_id))
    setAddProducedQty(String(line.produced_qty))
    setAddNotes(line.notes ?? '')
    setAddErr('')
    setAddOpen(true)
  }

  async function submitAddLine() {
    const taskId = Number(addTaskLineId)
    const qty = Number(addProducedQty)
    if (!Number.isFinite(taskId) || taskId <= 0) {
      setAddErr('Оберіть завдання з наряду на роботу порізки довгомірів.')
      return
    }
    if (!Number.isFinite(qty) || qty < 0) {
      setAddErr('К-сть має бути 0 або більше.')
      return
    }
    // Hours tracking прибрано з UI — backend все ще вимагає Decimal, тому
    // зберігаємо існуюче значення при редагуванні, інакше 0.00.
    const preservedHours =
      editIdx !== null ? (report.lines[editIdx]?.hours_spent ?? '0.00') : '0.00'
    const newLine: ProductionReportLineIn = {
      task_line_id: taskId,
      produced_qty: qty,
      hours_spent: preservedHours,
      material_consumed_qty: 0,
      consumed_from_lot_id: null,
      notes: addNotes,
    }
    const currentEditIdx = editIdx
    flushSync(() => {
      setAddErr('')
      setAddOpen(false)
    })
    try {
      const lines = wireLines(report.lines)
      if (currentEditIdx !== null) {
        lines[currentEditIdx] = newLine
      } else {
        lines.push(newLine)
      }
      await updateMut.mutateAsync({
        productionReportId,
        data: { lines } as never,
      })
    } catch (err) {
      setAddErr(formatApiError(err))
      setAddOpen(true)
    }
  }

  async function removeLine(idx: number) {
    const lines = wireLines(report.lines)
    lines.splice(idx, 1)
    await patch({ lines })
  }

  return (
    <>
      <DocEditorShell
        docId={docId}
        status={status}
        codeBadge="PR · ЗВІТ ВИРОБНИЦТВА ЗА ЗМІНУ"
        backLabel={messages.productionReports.title}
        backTo={{ to: '/production-reports/' }}
        subline={[
          { label: 'Проєкт', value: project?.code ?? '—', mono: !!project },
          {
            label: 'Виконавець',
            value:
              author?.full_name ||
              (author ? `${author.last_name} ${author.first_name}`.trim() : '—'),
          },
          { label: 'Дата', value: formatDate(new Date(report.shift_date)), mono: true },
          ...(report.posted_at
            ? [
                {
                  label: 'Готових',
                  value: `${totals.produced} шт`,
                  mono: true,
                },
              ]
            : []),
        ]}
        statusRail={{
          unsaved: false,
          canPost,
          onSaveDraft: undefined,
          onPost: readonly ? undefined : handlePost,
          onUnpost: readonly ? handleUnpost : undefined,
          onDelete: !readonly && status === 'draft' ? handleDelete : undefined,
          printLabel: 'Друк звіту',
          isPending: {
            saveDraft: updateMut.isPending,
            post: postMut.isPending,
            unpost: unpostMut.isPending,
            delete: deleteMut.isPending,
          },
          extraCards: (
            <div className="rounded-md border border-border bg-bg-card p-3.5">
              <div className="mb-2.5 text-[10px] font-semibold uppercase tracking-[0.1em] text-text-secondary">
                Прихідний ордер на товар
              </div>
              <div className="mb-3 flex items-center gap-2">
                <PackageCheck className="size-4 text-accent" aria-hidden />
                <span className="text-xs text-text-muted">
                  {report.goods_receipt_id != null
                    ? `GR #${report.goods_receipt_id}`
                    : status === 'posted'
                      ? 'Готово до створення'
                      : 'Доступно після проведення звіту'}
                </span>
              </div>
              <Button
                type="button"
                className="w-full"
                disabled={
                  status !== 'posted' || report.goods_receipt_id != null || createGrFromPr.isPending
                }
                onClick={() => createGrFromPr.mutate()}
                data-testid="pr-quick-create-gr-trigger"
              >
                {report.goods_receipt_id != null ? 'Створено' : 'Створити'}
              </Button>
            </div>
          ),
        }}
      >
        <div className="flex flex-col gap-3">
          {readonly && (
            <DocBanner kind="info" icon={Info} message="Звіт проведено — поля read-only." />
          )}

          <DocSection
            title="Шапка"
            icon={FileText}
            collapsible
            defaultCollapsed={readonly}
            hint={readonly ? 'read-only — звіт проведено' : 'Заповніть, щоб провести звіт'}
          >
            <div className="grid grid-cols-3 gap-3 p-3.5">
              <DocField label="Проєкт" required>
                <Select
                  value={report.project_id != null ? String(report.project_id) : ''}
                  onValueChange={(v) =>
                    patch({
                      project_id: v ? Number(v) : null,
                      work_order_id:
                        wo && wo.project_id !== Number(v) ? null : report.work_order_id,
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
                hint="Опційно — звіт можна здавати без наряду на роботу порізки довгомірів"
                error={
                  crossErr ? 'Наряд на роботу порізки довгомірів з іншого проєкту · 409' : undefined
                }
              >
                <Select
                  value={report.work_order_id != null ? String(report.work_order_id) : '__null__'}
                  onValueChange={(v) =>
                    patch({ work_order_id: v === '__null__' ? null : Number(v) })
                  }
                  disabled={readonly || report.project_id == null}
                >
                  <SelectTrigger size="sm" className="w-full">
                    <SelectValue
                      placeholder={
                        report.project_id == null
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

              <DocField label="Дата зміни">
                <DateField
                  value={report.shift_date}
                  disabled={readonly}
                  onCommit={(v) => patch({ shift_date: v })}
                />
              </DocField>

              <DocField label="Виконавець" required hint="Зазвичай — поточний користувач">
                <div className="flex h-9 items-center rounded-md border border-border bg-bg-card px-3 text-xs text-text-secondary">
                  {author ? (
                    <span className="inline-flex items-baseline gap-2">
                      <span className="font-mono text-text-secondary">{author.tab_no}</span>
                      <span>
                        {author.full_name || `${author.last_name} ${author.first_name}`.trim()}
                      </span>
                    </span>
                  ) : (
                    '—'
                  )}
                </div>
              </DocField>

              <DocField label="Примітки до зміни" span={2}>
                <TextField
                  value={report.notes ?? ''}
                  placeholder="Простої, проблеми, інші заувваження"
                  disabled={readonly}
                  onCommit={(v) => patch({ notes: v })}
                />
              </DocField>
            </div>
          </DocSection>

          <DocSection
            title="Позиції звіту"
            icon={ClipboardList}
            hint={`${lineCount} ${lineCount === 1 ? 'позиція' : 'позицій'} · нуль stock-транзакцій · це лише факт виконання`}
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
                icon={CheckCircle2}
                title="Позицій ще немає"
                body={
                  report.work_order_id != null
                    ? 'Оберіть завдання з наряду на роботу порізки довгомірів або додайте деталь з BOM.'
                    : 'Додайте деталь, вузол або вкажіть наряд на роботу порізки довгомірів для task lines.'
                }
                ctaLabel="Додати першу позицію"
                disabled={readonly}
                onAdd={openAddLine}
              />
            ) : (
              <DocLineTable>
                <DocLineTableHead columns={LINE_COLUMNS} hasActions={!readonly} />
                <tbody>
                  {report.lines.map((line, idx) => {
                    const f = extractTaskLineFields(line.task_line_id)
                    return (
                      <tr key={line.id} className="border-t border-border-light">
                        <td className="px-3 py-2 font-mono text-[11px] text-text-muted">
                          {String(idx + 1).padStart(2, '0')}
                        </td>
                        <td className="px-3 py-2 text-xs text-text-primary">{f.name}</td>
                        <td className="px-3 py-2 font-mono text-[11px] text-text-secondary">
                          {f.code}
                        </td>
                        <td
                          className={`px-3 py-2 text-right font-mono text-xs ${
                            line.produced_qty > 0 ? 'text-accent' : ''
                          }`}
                        >
                          {line.produced_qty}
                        </td>
                        <td className="px-3 py-2 text-xs text-text-secondary">шт</td>
                        <td className="px-3 py-2 text-xs text-text-secondary">Склад</td>
                        {!readonly && (
                          <td className="px-3 py-2 text-center">
                            <div className="inline-flex items-center gap-2">
                              <button
                                type="button"
                                onClick={() => openEditLine(idx)}
                                className="text-text-muted hover:text-accent"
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

      <Dialog open={addOpen} onOpenChange={setAddOpen}>
        <DialogContent className="max-w-md">
          <DialogHeader>
            <DialogTitle>
              {editIdx !== null ? 'Редагувати позицію звіту' : 'Додати позицію звіту'}
            </DialogTitle>
            <DialogDescription>
              {report.work_order_id == null
                ? 'Спочатку оберіть наряд на роботу порізки довгомірів у шапці — без нього немає завдань для звіту.'
                : 'Оберіть завдання з наряду на роботу порізки довгомірів та вкажіть скільки виготовлено.'}
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <div className="space-y-1">
              <Label htmlFor="pr-line-task">Завдання з наряду на роботу порізки довгомірів</Label>
              <Select
                value={addTaskLineId}
                onValueChange={(v) => setAddTaskLineId(v)}
                disabled={report.work_order_id == null}
              >
                <SelectTrigger id="pr-line-task" size="sm" className="w-full">
                  <SelectValue
                    placeholder={
                      report.work_order_id == null
                        ? 'Спочатку оберіть наряд на роботу порізки довгомірів'
                        : taskLines.length === 0
                          ? 'У наряді на роботу порізки довгомірів немає завдань'
                          : 'Оберіть завдання…'
                    }
                  />
                </SelectTrigger>
                <SelectContent>
                  {taskLines.map((tl) => (
                    <SelectItem key={tl.id} value={String(tl.id)}>
                      #{tl.id} · {tl.part_name ?? tl.part_code ?? `assembly#${tl.assembly_id}`} ·{' '}
                      {tl.quantity} шт
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="space-y-1">
              <Label htmlFor="pr-line-qty">Готових</Label>
              <Input
                id="pr-line-qty"
                inputMode="numeric"
                value={addProducedQty}
                onChange={(e) => setAddProducedQty(e.target.value)}
                placeholder="0"
              />
            </div>
            <div className="space-y-1">
              <Label htmlFor="pr-line-notes">Нотатки</Label>
              <Input
                id="pr-line-notes"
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
            <Button type="button" variant="ghost" onClick={() => setAddOpen(false)}>
              Скасувати
            </Button>
            <Button
              type="button"
              onClick={() => void submitAddLine()}
              disabled={updateMut.isPending || report.work_order_id == null}
            >
              {editIdx !== null ? 'Зберегти' : 'Додати'}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </>
  )
}

function wireLines(
  lines: ReadonlyArray<{
    task_line_id: number
    produced_qty: number
    hours_spent: string
    material_consumed_qty: number
    consumed_from_lot_id: number | null
    notes: string
  }>,
): ProductionReportLineIn[] {
  return lines.map((l) => ({
    task_line_id: l.task_line_id,
    produced_qty: l.produced_qty,
    hours_spent: l.hours_spent,
    material_consumed_qty: l.material_consumed_qty,
    consumed_from_lot_id: l.consumed_from_lot_id,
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
