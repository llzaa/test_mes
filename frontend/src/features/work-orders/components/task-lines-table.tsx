import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { Tooltip, TooltipContent, TooltipProvider, TooltipTrigger } from '@/components/ui/tooltip'
import { projectAssembliesQuery, projectPartsQuery } from '@/features/bom/queries/bom-query'
import { useCreateTaskLine } from '@/features/work-orders/hooks/use-create-task-line'
import { useDeleteTaskLine } from '@/features/work-orders/hooks/use-delete-task-line'
import { useUpdateTaskLine } from '@/features/work-orders/hooks/use-update-task-line'
import {
  assembliesAvailabilityQuery,
  partsAvailabilityQuery,
} from '@/features/work-orders/queries/availability-query'
import { operationsQuery } from '@/features/work-orders/queries/operations-query'
import { projectDeficitsQuery } from '@/features/work-orders/queries/work-order-detail-query'
import type { WoStatus, WoType } from '@/features/work-orders/types'
import { canEditPlannedQty } from '@/features/work-orders/utils/can-edit-line'
import type { AssemblySchema } from '@/lib/api/generated/types.ts/assemblySchema'
import type { OperationOut } from '@/lib/api/generated/types.ts/operationOut'
import type { PartSchema } from '@/lib/api/generated/types.ts/partSchema'
import type { TaskLineOut } from '@/lib/api/generated/types.ts/taskLineOut'
import { formatNumber } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { useQuery } from '@tanstack/react-query'
import { Pencil, Plus, Trash2, Wand2, X } from 'lucide-react'
import { type KeyboardEvent, type ReactNode, useMemo, useState } from 'react'
import { toast } from 'sonner'
import { AssemblyAutoFillDialog } from './assembly-auto-fill-dialog'
import { DrawingViewerLink } from './drawing-viewer-link'
import { MaterialAutoFillDialog } from './material-auto-fill-dialog'

interface TaskLinesTableProps {
  lines: readonly TaskLineOut[]
  workOrderId: number
  woStatus: WoStatus
  woType: WoType
  projectId: number
  pulsedIds?: ReadonlySet<number>
}

interface FormDraft {
  targetId: number | null
  quantity: string
}

const EMPTY_DRAFT: FormDraft = { targetId: null, quantity: '' }

/**
 * Task lines (Завдання) — деталі що треба порізати.
 * Display columns: №, Назва деталі, Кількість якої не вистачає, Довжина,
 * Посилання на креслення. Add/Edit/Delete UX збережено для DRAFT WO.
 */
export function TaskLinesTable({
  lines,
  workOrderId,
  woStatus,
  woType,
  projectId,
  pulsedIds,
}: TaskLinesTableProps) {
  const updateLine = useUpdateTaskLine(workOrderId)
  const createLine = useCreateTaskLine(workOrderId)
  const deleteLine = useDeleteTaskLine(workOrderId)

  const editPlanned = canEditPlannedQty(woStatus)

  const [adding, setAdding] = useState(false)
  const [editingId, setEditingId] = useState<number | null>(null)
  const [draft, setDraft] = useState<FormDraft>(EMPTY_DRAFT)
  const [formError, setFormError] = useState<string | null>(null)
  const [confirmDeleteId, setConfirmDeleteId] = useState<number | null>(null)
  const [autoFillOpen, setAutoFillOpen] = useState(false)

  const operations = useQuery(operationsQuery())
  const partsQ = useQuery({ ...projectPartsQuery(projectId), enabled: woType === 'cutter' })
  const assembliesQ = useQuery({
    ...projectAssembliesQuery(projectId),
    enabled: woType !== 'cutter',
  })
  const partsAvailQ = useQuery({
    ...partsAvailabilityQuery(projectId, workOrderId),
    enabled: woType === 'cutter',
  })
  const assembliesAvailQ = useQuery({
    ...assembliesAvailabilityQuery(projectId, workOrderId),
    enabled: woType !== 'cutter',
  })
  const deficitsQ = useQuery(projectDeficitsQuery(projectId))
  const deficitByPartId = useMemo(() => {
    const m = new Map<number, number>()
    for (const p of deficitsQ.data?.parts_index ?? []) {
      m.set(p.id, p.deficit)
    }
    return m
  }, [deficitsQ.data])
  // Welder: дефіцит завдання рахується по вузлу (скільки ще треба зібрати).
  const deficitByAssemblyId = useMemo(() => {
    const m = new Map<number, number>()
    for (const a of deficitsQ.data?.assemblies_index ?? []) {
      m.set(a.id, a.still_needed)
    }
    return m
  }, [deficitsQ.data])
  const hasAnyDeficit = useMemo(() => {
    for (const v of deficitByPartId.values()) if (v > 0) return true
    return false
  }, [deficitByPartId])
  const existingPartIds = useMemo(() => {
    const s = new Set<number>()
    for (const line of lines) if (line.part_id != null) s.add(line.part_id)
    return s
  }, [lines])

  const compatibleOps = (operations.data ?? []).filter(
    (o: OperationOut) => o.is_active && o.work_order_types.includes(woType),
  )
  const targets: ReadonlyArray<{ id: number; code: string; name: string }> =
    woType === 'cutter'
      ? ((partsQ.data ?? []) as readonly PartSchema[])
      : ((assembliesQ.data ?? []) as readonly AssemblySchema[])

  const availabilityById: Map<number, { text: string; tone: 'muted' | 'destructive' }> = new Map()
  if (woType === 'cutter') {
    for (const row of partsAvailQ.data ?? []) {
      const mm = row.available_material_mm
      availabilityById.set(row.part_id, {
        text: `${formatNumber(mm)} ${messages.workOrders.availability.mmSuffix}`,
        tone: mm > 0 ? 'muted' : 'destructive',
      })
    }
  } else {
    for (const row of assembliesAvailQ.data ?? []) {
      const m = row.max_buildable
      let text: string
      let tone: 'muted' | 'destructive' = 'muted'
      if (m === null) {
        text = messages.workOrders.availability.nestedBom
      } else if (m === 0) {
        text = messages.workOrders.availability.noParts
        tone = 'destructive'
      } else {
        text = `${messages.workOrders.availability.maxBuildablePrefix} ${m} ${messages.workOrders.availability.maxBuildableSuffix}`
      }
      availabilityById.set(row.assembly_id, { text, tone })
    }
  }

  const beginAdd = () => {
    setEditingId(null)
    setAdding(true)
    setDraft(EMPTY_DRAFT)
    setFormError(null)
  }
  const beginEdit = (line: TaskLineOut) => {
    setAdding(false)
    setEditingId(line.id)
    setDraft({
      targetId: line.part_id ?? line.assembly_id ?? null,
      quantity: String(line.quantity),
    })
    setFormError(null)
  }
  const cancelForm = () => {
    setAdding(false)
    setEditingId(null)
    setDraft(EMPTY_DRAFT)
    setFormError(null)
  }

  type ValidatedDraft = { operationId: number; targetId: number; qty: number }
  const validateDraft = (): ValidatedDraft | null => {
    const qty = Number(draft.quantity)
    const operationId = compatibleOps[0]?.id ?? null
    if (operationId == null || draft.targetId == null || !Number.isFinite(qty) || qty <= 0) {
      setFormError(messages.workOrders.taskAdd.validation.allRequired)
      return null
    }
    return { operationId, targetId: draft.targetId, qty }
  }

  const submitAdd = async () => {
    setFormError(null)
    const valid = validateDraft()
    if (!valid) return
    try {
      await createLine.mutateAsync({
        workOrderId,
        data: {
          operation_id: valid.operationId,
          part_id: woType === 'cutter' ? valid.targetId : null,
          assembly_id: woType !== 'cutter' ? valid.targetId : null,
          quantity: valid.qty,
          norm_hours_per_unit: null,
          store_transfer_quantity: null,
          notes: '',
        },
      })
      cancelForm()
    } catch {
      setFormError(messages.workOrders.taskAdd.validation.allRequired)
    }
  }

  const submitEdit = async () => {
    if (editingId == null) return
    setFormError(null)
    const valid = validateDraft()
    if (!valid) return
    try {
      await updateLine.mutateAsync({
        lineId: editingId,
        data: {
          operation_id: valid.operationId,
          part_id: woType === 'cutter' ? valid.targetId : null,
          assembly_id: woType !== 'cutter' ? valid.targetId : null,
          quantity: valid.qty,
        },
      })
      toast.success(messages.workOrders.taskAdd.updated)
      cancelForm()
    } catch {
      setFormError(messages.workOrders.taskAdd.validation.allRequired)
    }
  }

  const submitDelete = async () => {
    if (confirmDeleteId == null) return
    try {
      await deleteLine.mutateAsync({ lineId: confirmDeleteId })
      setConfirmDeleteId(null)
    } catch {
      setConfirmDeleteId(null)
    }
  }

  const handleFormKeyDown = (mode: 'add' | 'edit') => (e: KeyboardEvent<HTMLDivElement>) => {
    if (e.key === 'Enter') {
      e.preventDefault()
      void (mode === 'add' ? submitAdd() : submitEdit())
    } else if (e.key === 'Escape') {
      e.preventDefault()
      cancelForm()
    }
  }

  return (
    <div data-slot="task-lines-table">
      {editPlanned && !adding && editingId == null && (
        <div className="flex items-center justify-end gap-2 border-b border-border px-3 py-2">
          {woType === 'cutter' && (
            <TooltipProvider delayDuration={200}>
              <Tooltip>
                <TooltipTrigger asChild>
                  <span>
                    <Button
                      type="button"
                      size="sm"
                      variant="outline"
                      disabled={!hasAnyDeficit}
                      onClick={() => setAutoFillOpen(true)}
                      data-testid="task-autofill-trigger"
                    >
                      <Wand2 className="mr-1 size-3.5" aria-hidden />
                      {messages.workOrders.materialAutoFill.trigger}
                    </Button>
                  </span>
                </TooltipTrigger>
                {!hasAnyDeficit && (
                  <TooltipContent>
                    {messages.workOrders.materialAutoFill.triggerDisabled}
                  </TooltipContent>
                )}
              </Tooltip>
            </TooltipProvider>
          )}
          {woType === 'welder' && (
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={() => setAutoFillOpen(true)}
              data-testid="task-autofill-trigger"
            >
              <Wand2 className="mr-1 size-3.5" aria-hidden />
              {messages.workOrders.assemblyAutoFill.trigger}
            </Button>
          )}
          <Button type="button" size="sm" onClick={beginAdd} data-testid="task-add-trigger">
            <Plus className="mr-1 size-3.5" aria-hidden />
            {messages.workOrders.taskAdd.trigger}
          </Button>
        </div>
      )}

      {lines.length === 0 && !adding ? (
        <p className="px-3 py-6 text-center text-sm text-muted-foreground">
          {messages.workOrders.lineEmpty.task}
        </p>
      ) : (
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="w-12">{messages.workOrders.lineColumns.idx}</TableHead>
              <TableHead>
                {woType === 'welder'
                  ? messages.workOrders.lineColumns.assembly
                  : messages.workOrders.lineColumns.part}
              </TableHead>
              <TableHead className="text-right">
                {messages.workOrders.lineColumns.planned}
              </TableHead>
              <TableHead className="text-right">
                {messages.workOrders.lineColumns.deficit}
              </TableHead>
              {/* Довжина/Креслення — лише для cutter (вузол їх не має). */}
              {woType === 'cutter' && (
                <>
                  <TableHead className="text-right">
                    {messages.workOrders.lineColumns.length}
                  </TableHead>
                  <TableHead className="w-44">{messages.workOrders.lineColumns.drawing}</TableHead>
                </>
              )}
              {editPlanned && <TableHead className="w-32 text-right">—</TableHead>}
            </TableRow>
          </TableHeader>
          <TableBody>
            {adding && (
              <TaskFormRow
                idxLabel="+"
                draft={draft}
                error={formError}
                targets={targets}
                availabilityById={availabilityById}
                woType={woType}
                pending={createLine.isPending}
                submitLabel={messages.workOrders.taskAdd.save}
                pendingLabel={messages.workOrders.taskAdd.saving}
                onChange={setDraft}
                onSubmit={submitAdd}
                onCancel={cancelForm}
                onKeyDown={handleFormKeyDown('add')}
                showActionsCol={editPlanned}
                testIdPrefix="task-add"
              />
            )}
            {lines.map((line, idx) =>
              editingId === line.id ? (
                <TaskFormRow
                  key={line.id}
                  idxLabel={idx + 1}
                  draft={draft}
                  error={formError}
                  targets={targets}
                  availabilityById={availabilityById}
                  woType={woType}
                  pending={updateLine.isPending}
                  submitLabel={messages.workOrders.taskAdd.save}
                  pendingLabel={messages.workOrders.taskAdd.saving}
                  onChange={setDraft}
                  onSubmit={submitEdit}
                  onCancel={cancelForm}
                  onKeyDown={handleFormKeyDown('edit')}
                  showActionsCol={editPlanned}
                  testIdPrefix={`task-edit-${line.id}`}
                />
              ) : (
                <DisplayRow
                  key={line.id}
                  line={line}
                  idx={idx}
                  woType={woType}
                  deficit={
                    woType === 'welder'
                      ? line.assembly_id != null
                        ? deficitByAssemblyId.get(line.assembly_id)
                        : undefined
                      : line.part_id != null
                        ? deficitByPartId.get(line.part_id)
                        : undefined
                  }
                  editPlanned={editPlanned}
                  pulsed={pulsedIds?.has(line.id) ?? false}
                  onBeginEdit={() => beginEdit(line)}
                  onBeginDelete={() => setConfirmDeleteId(line.id)}
                />
              ),
            )}
          </TableBody>
        </Table>
      )}

      <ConfirmDialog
        open={confirmDeleteId != null}
        onOpenChange={(next) => {
          if (!next) setConfirmDeleteId(null)
        }}
        title={messages.workOrders.taskAdd.deleteConfirm.title}
        description={messages.workOrders.taskAdd.deleteConfirm.description}
        variant="destructive"
        confirmLabel={messages.workOrders.taskAdd.deleteConfirm.confirm}
        isPending={deleteLine.isPending}
        onConfirm={submitDelete}
      />

      {woType === 'cutter' && (
        <MaterialAutoFillDialog
          open={autoFillOpen}
          onOpenChange={setAutoFillOpen}
          workOrderId={workOrderId}
          projectId={projectId}
          existingPartIds={existingPartIds}
        />
      )}
      {woType === 'welder' && (
        <AssemblyAutoFillDialog
          open={autoFillOpen}
          onOpenChange={setAutoFillOpen}
          workOrderId={workOrderId}
          projectId={projectId}
          hasExistingTaskLines={lines.length > 0}
        />
      )}
    </div>
  )
}

interface DisplayRowProps {
  line: TaskLineOut
  idx: number
  woType: WoType
  deficit: number | undefined
  editPlanned: boolean
  pulsed: boolean
  onBeginEdit: () => void
  onBeginDelete: () => void
}

function DisplayRow({
  line,
  idx,
  woType,
  deficit,
  editPlanned,
  pulsed,
  onBeginEdit,
  onBeginDelete,
}: DisplayRowProps) {
  return (
    <TableRow
      data-line-id={line.id}
      data-testid={`task-line-${line.id}`}
      className={cn(pulsed && 'cut-plan-task-flash')}
    >
      <TableCell className="font-mono text-xs text-muted-foreground">{idx + 1}</TableCell>
      <TableCell>
        <div className="flex flex-col">
          <span className="font-medium">
            {line.part_name ?? line.assembly_name ?? (
              <span className="text-muted-foreground">—</span>
            )}
          </span>
          {(line.part_code ?? line.assembly_code) && (
            <span className="font-mono text-[11px] text-muted-foreground">
              {line.part_code ?? line.assembly_code}
            </span>
          )}
        </div>
      </TableCell>
      <TableCell className="text-right font-mono tabular-nums text-sm">{line.quantity}</TableCell>
      <TableCell className="text-right font-mono tabular-nums text-sm">
        {deficit == null ? <span className="text-muted-foreground">—</span> : deficit}
      </TableCell>
      {/* Довжина/Креслення — лише cutter (вузол їх не має). */}
      {woType === 'cutter' && (
        <>
          <TableCell className="text-right font-mono tabular-nums text-sm">
            {line.part_length_mm == null ? (
              <span className="text-muted-foreground">—</span>
            ) : (
              `${line.part_length_mm} мм`
            )}
          </TableCell>
          <TableCell>
            {line.part_drawing_sheet_id != null && line.part_drawing_sheet_no ? (
              <DrawingViewerLink
                sheetId={line.part_drawing_sheet_id}
                label={line.part_drawing_sheet_no}
              />
            ) : (
              <span className="text-muted-foreground">—</span>
            )}
          </TableCell>
        </>
      )}
      {editPlanned && (
        <TableCell className="text-right">
          <div className="inline-flex gap-1">
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              onClick={onBeginEdit}
              aria-label={messages.workOrders.taskAdd.editAria}
              data-testid={`task-line-edit-${line.id}`}
            >
              <Pencil className="size-4" aria-hidden />
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="icon-sm"
              onClick={onBeginDelete}
              aria-label={messages.workOrders.taskAdd.deleteAria}
              data-testid={`task-line-delete-${line.id}`}
              className="text-destructive hover:text-destructive"
            >
              <Trash2 className="size-4" aria-hidden />
            </Button>
          </div>
        </TableCell>
      )}
    </TableRow>
  )
}

interface TaskFormRowProps {
  idxLabel: ReactNode
  draft: FormDraft
  error: string | null
  targets: ReadonlyArray<{ id: number; code: string; name: string }>
  availabilityById: Map<number, { text: string; tone: 'muted' | 'destructive' }>
  woType: WoType
  pending: boolean
  submitLabel: string
  pendingLabel: string
  onChange: (next: FormDraft) => void
  onSubmit: () => void
  onCancel: () => void
  onKeyDown: (e: KeyboardEvent<HTMLDivElement>) => void
  showActionsCol: boolean
  testIdPrefix: string
}

function TaskFormRow({
  idxLabel,
  draft,
  error,
  targets,
  availabilityById,
  woType,
  pending,
  submitLabel,
  pendingLabel,
  onChange,
  onSubmit,
  onCancel,
  onKeyDown,
  showActionsCol,
  testIdPrefix,
}: TaskFormRowProps) {
  return (
    <TableRow data-testid={`${testIdPrefix}-row`} onKeyDown={onKeyDown} data-edit-mode="true">
      <TableCell className="font-mono text-xs text-muted-foreground">{idxLabel}</TableCell>
      <TableCell>
        <Select
          value={draft.targetId != null ? String(draft.targetId) : undefined}
          onValueChange={(v) => onChange({ ...draft, targetId: Number(v) })}
        >
          <SelectTrigger className="w-full" aria-label={messages.workOrders.taskAdd.fields.target}>
            <SelectValue
              placeholder={
                woType === 'cutter'
                  ? messages.workOrders.taskAdd.fields.targetPlaceholderPart
                  : messages.workOrders.taskAdd.fields.targetPlaceholderAssembly
              }
            />
          </SelectTrigger>
          <SelectContent>
            {targets.map((t) => (
              <SelectItem key={t.id} value={String(t.id)}>
                <span className="font-medium">{t.name}</span>
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </TableCell>
      <TableCell className="text-right">
        <Input
          type="number"
          min="1"
          value={draft.quantity}
          onChange={(e) => onChange({ ...draft, quantity: e.target.value })}
          aria-label={messages.workOrders.taskAdd.fields.quantity}
          className="text-right font-mono tabular-nums"
          placeholder={messages.workOrders.taskAdd.fields.quantity}
        />
      </TableCell>
      {/* error spans середні колонки: welder = дефіцит(1); cutter = дефіцит+довжина+креслення(3). */}
      <TableCell colSpan={woType === 'welder' ? (showActionsCol ? 1 : 2) : showActionsCol ? 3 : 4}>
        {error && (
          <p className="text-xs text-destructive" role="alert">
            {error}
          </p>
        )}
      </TableCell>
      {showActionsCol && (
        <TableCell className="text-right">
          <div className="inline-flex gap-1">
            <Button
              type="button"
              size="sm"
              onClick={onSubmit}
              disabled={pending}
              data-testid={`${testIdPrefix}-save`}
            >
              {pending ? pendingLabel : submitLabel}
            </Button>
            <Button
              type="button"
              variant="outline"
              size="icon-sm"
              onClick={onCancel}
              disabled={pending}
              aria-label={messages.workOrders.taskAdd.cancel}
              data-testid={`${testIdPrefix}-cancel`}
            >
              <X className="size-4" />
            </Button>
          </div>
        </TableCell>
      )}
    </TableRow>
  )
}
