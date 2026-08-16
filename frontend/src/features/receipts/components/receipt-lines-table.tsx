// Inline edit pattern: useOptimistic + RHF onBlur per-cell autosave (matches WO pattern). See spec §10.1 TBD-01.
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
import { materialCatalogQuery } from '@/features/references/queries/material-catalog-query'
import { useAddReceiptLine } from '@/features/receipts/hooks/use-add-receipt-line'
import { useDeleteReceiptLine } from '@/features/receipts/hooks/use-delete-receipt-line'
import { useUpdateReceiptLine } from '@/features/receipts/hooks/use-update-receipt-line'
import { InlineCell } from '@/features/work-orders/components/inline-cell'
import type { MaterialOut } from '@/lib/api/generated/types.ts/materialOut'
import type { StockReceiptLineOut } from '@/lib/api/generated/types.ts/stockReceiptLineOut'
import type { StockReceiptOut } from '@/lib/api/generated/types.ts/stockReceiptOut'
import { parseDecimal } from '@/lib/format/decimal'
import { formatMaterial } from '@/lib/format/material'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'

/**
 * Receipt lines CRUD table (W4-B15, T4.15).
 *
 * Editable window — `status === 'draft'` only:
 *   - Inline edits on `quantity` (positive int), `length_mm` (nullable
 *     positive int), `weight_kg` (nullable Decimal string), `notes`.
 *   - "Додати рядок" button reveals an Add-Row dialog with material
 *     picker + numeric inputs.
 *   - Per-row delete with confirmation.
 *
 * `material_id` is *not* mutable on existing lines (backend
 * `StockReceiptLineUpdate` schema). To swap the catalog target, delete
 * the line and re-add.
 *
 * Lines may reference `part_id` or `assembly_id` instead of `material_id`
 * (some legacy/seeded receipts), so the "Матеріал" column resolves via
 * the catalog when possible and falls back to a `Деталь #id` /
 * `Складання #id` label otherwise. The Add-Row picker is material-only
 * for MVP — non-material receipt lines are seeded server-side, not
 * UI-created.
 */
interface ReceiptLinesTableProps {
  receipt: StockReceiptOut
  projectId: number
}

interface AddDraft {
  materialId: number | null
  quantity: string
  lengthMm: string
  weightKg: string
  notes: string
}

const EMPTY_ADD_DRAFT: AddDraft = {
  materialId: null,
  quantity: '',
  lengthMm: '',
  weightKg: '',
  notes: '',
}

interface DeleteTarget {
  lineId: number
  index: number
}

export function ReceiptLinesTable({ receipt, projectId }: ReceiptLinesTableProps) {
  const { data: materials } = useSuspenseQuery(materialCatalogQuery(projectId))
  const editable = receipt.status === 'draft'

  const updateMutation = useUpdateReceiptLine(receipt.id, projectId)
  const addMutation = useAddReceiptLine(receipt.id, projectId)
  const deleteMutation = useDeleteReceiptLine(receipt.id, projectId)

  const [addOpen, setAddOpen] = useState(false)
  const [addDraft, setAddDraft] = useState<AddDraft>(EMPTY_ADD_DRAFT)
  const [addError, setAddError] = useState<string | null>(null)
  const [deleteTarget, setDeleteTarget] = useState<DeleteTarget | null>(null)

  const materialById = useMemo(() => {
    const map = new Map<number, MaterialOut>()
    for (const m of materials) map.set(m.id, m)
    return map
  }, [materials])

  const resolveLineLabel = (line: StockReceiptLineOut): string => {
    if (line.material_id != null) {
      const m = materialById.get(line.material_id)
      if (m) return formatMaterial(m)
      return `#${line.material_id}`
    }
    if (line.part_id != null) return `${messages.receipts.lines.partLabel} #${line.part_id}`
    if (line.assembly_id != null) {
      return `${messages.receipts.lines.assemblyLabel} #${line.assembly_id}`
    }
    return '—'
  }

  const resetAdd = () => {
    setAddOpen(false)
    setAddDraft(EMPTY_ADD_DRAFT)
    setAddError(null)
  }

  const submitAdd = async () => {
    if (addDraft.materialId == null) {
      setAddError(messages.receipts.lines.errors.pickMaterial)
      return
    }
    const qty = Number.parseInt(addDraft.quantity.trim(), 10)
    if (!Number.isFinite(qty) || qty <= 0) {
      setAddError(messages.receipts.lines.errors.qtyInvalid)
      return
    }
    setAddError(null)

    const lengthRaw = addDraft.lengthMm.trim()
    const lengthMm = lengthRaw === '' ? null : Number.parseInt(lengthRaw, 10)
    if (lengthMm !== null && (!Number.isFinite(lengthMm) || lengthMm <= 0)) {
      setAddError(messages.receipts.lines.errors.lengthInvalid)
      return
    }

    const weightRaw = addDraft.weightKg.trim()
    let weightKg: string | null = null
    if (weightRaw !== '') {
      const parsed = parseDecimal(weightRaw)
      if (parsed === null || parsed <= 0) {
        setAddError(messages.receipts.lines.errors.weightInvalid)
        return
      }
      weightKg = String(parsed)
    }

    try {
      await addMutation.mutateAsync({
        stockReceiptId: receipt.id,
        data: {
          material_id: addDraft.materialId,
          quantity: qty,
          length_mm: lengthMm,
          weight_kg: weightKg,
          notes: addDraft.notes,
        },
      })
      resetAdd()
    } catch {
      // Hook surfaces the toast; keep the dialog open for retry.
    }
  }

  const confirmDelete = async () => {
    if (!deleteTarget) return
    try {
      await deleteMutation.mutateAsync({ stockReceiptId: receipt.id, lineId: deleteTarget.lineId })
      setDeleteTarget(null)
    } catch {
      // Hook surfaces the toast.
    }
  }

  const isEmpty = receipt.lines.length === 0

  return (
    <section data-slot="receipt-lines-table" aria-label={messages.receipts.lines.title}>
      <div className="mb-3 flex items-center justify-between">
        <h2 className="text-base font-semibold">{messages.receipts.lines.title}</h2>
        {editable && (
          <Button
            type="button"
            size="sm"
            onClick={() => {
              setAddDraft(EMPTY_ADD_DRAFT)
              setAddError(null)
              setAddOpen(true)
            }}
            data-testid="receipt-line-add-trigger"
          >
            {messages.receipts.lines.add}
          </Button>
        )}
      </div>

      {isEmpty ? (
        <p className="rounded-md border border-dashed px-3 py-6 text-center text-sm text-muted-foreground">
          {messages.receipts.lines.empty}
        </p>
      ) : (
        <div className="rounded-md border border-border bg-card">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="w-12">{messages.receipts.lines.columns.number}</TableHead>
                <TableHead>{messages.receipts.lines.columns.material}</TableHead>
                <TableHead className="text-right">
                  {messages.receipts.lines.columns.quantity}
                </TableHead>
                <TableHead className="text-right">
                  {messages.receipts.lines.columns.lengthMm}
                </TableHead>
                <TableHead className="text-right">
                  {messages.receipts.lines.columns.weightKg}
                </TableHead>
                <TableHead>{messages.receipts.lines.columns.notes}</TableHead>
                {editable && (
                  <TableHead className="w-16 text-right">
                    {messages.receipts.lines.columns.actions}
                  </TableHead>
                )}
              </TableRow>
            </TableHeader>
            <TableBody>
              {receipt.lines.map((line, idx) => (
                <TableRow key={line.id} data-receipt-line-row-id={line.id}>
                  <TableCell className="font-mono tabular-nums text-muted-foreground">
                    {idx + 1}
                  </TableCell>
                  <TableCell>{resolveLineLabel(line)}</TableCell>
                  <TableCell className="p-0 text-right">
                    <InlineCell<string>
                      value={String(line.quantity)}
                      disabled={!editable}
                      align="right"
                      inputMode="numeric"
                      aria-label={messages.receipts.lines.columns.quantity}
                      format={(v) => v}
                      parse={(raw) => {
                        const t = raw.trim()
                        if (t === '') return null // quantity is required
                        const n = Number.parseInt(t, 10)
                        return Number.isFinite(n) && n > 0 ? String(n) : null
                      }}
                      onSave={async (v) => {
                        await updateMutation.mutateAsync({
                          stockReceiptId: receipt.id,
                          lineId: line.id,
                          data: { quantity: Number.parseInt(v, 10) },
                        })
                      }}
                    />
                  </TableCell>
                  <TableCell className="p-0 text-right">
                    <InlineCell<string>
                      value={line.length_mm != null ? String(line.length_mm) : ''}
                      disabled={!editable}
                      align="right"
                      inputMode="numeric"
                      aria-label={messages.receipts.lines.columns.lengthMm}
                      format={(v) => v}
                      parse={(raw) => {
                        const t = raw.trim()
                        if (t === '') return ''
                        const n = Number.parseInt(t, 10)
                        return Number.isFinite(n) && n > 0 ? String(n) : null
                      }}
                      onSave={async (v) => {
                        await updateMutation.mutateAsync({
                          stockReceiptId: receipt.id,
                          lineId: line.id,
                          data: { length_mm: v === '' ? null : Number.parseInt(v, 10) },
                        })
                      }}
                    />
                  </TableCell>
                  <TableCell className="p-0 text-right">
                    <InlineCell<string>
                      value={line.weight_kg ?? ''}
                      disabled={!editable}
                      align="right"
                      inputMode="decimal"
                      aria-label={messages.receipts.lines.columns.weightKg}
                      format={(v) => v}
                      parse={(raw) => {
                        const t = raw.trim()
                        if (t === '') return ''
                        const n = parseDecimal(t)
                        return n === null || n <= 0 ? null : String(n)
                      }}
                      onSave={async (v) => {
                        await updateMutation.mutateAsync({
                          stockReceiptId: receipt.id,
                          lineId: line.id,
                          data: { weight_kg: v === '' ? null : v },
                        })
                      }}
                    />
                  </TableCell>
                  <TableCell className="p-0">
                    <InlineCell<string>
                      value={line.notes}
                      disabled={!editable}
                      aria-label={messages.receipts.lines.columns.notes}
                      format={(v) => v}
                      parse={(raw) => raw}
                      onSave={async (v) => {
                        await updateMutation.mutateAsync({
                          stockReceiptId: receipt.id,
                          lineId: line.id,
                          data: { notes: v },
                        })
                      }}
                    />
                  </TableCell>
                  {editable && (
                    <TableCell className="text-right">
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon-sm"
                        onClick={() => setDeleteTarget({ lineId: line.id, index: idx + 1 })}
                        aria-label={messages.receipts.lines.delete}
                        data-testid={`receipt-line-delete-${line.id}`}
                      >
                        <Trash2 className="size-4" />
                      </Button>
                    </TableCell>
                  )}
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </div>
      )}

      {/* Add-row dialog --------------------------------------------------- */}
      <Dialog
        open={addOpen}
        onOpenChange={(o) => {
          if (!o) resetAdd()
          else setAddOpen(true)
        }}
      >
        <DialogContent data-slot="receipt-line-add-dialog" className="max-w-md">
          <DialogHeader>
            <DialogTitle>{messages.receipts.lines.add}</DialogTitle>
            <DialogDescription>{messages.receipts.lines.addForm.description}</DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <div className="space-y-1">
              <label htmlFor="receipt-line-material" className="text-sm font-medium">
                {messages.receipts.lines.addForm.material}
              </label>
              <Select
                value={addDraft.materialId != null ? String(addDraft.materialId) : undefined}
                onValueChange={(v) => setAddDraft((d) => ({ ...d, materialId: Number(v) }))}
              >
                <SelectTrigger
                  id="receipt-line-material"
                  data-testid="receipt-line-add-material"
                  aria-label={messages.receipts.lines.addForm.material}
                >
                  <SelectValue placeholder={messages.receipts.lines.addForm.materialPlaceholder} />
                </SelectTrigger>
                <SelectContent>
                  {materials.map((m) => (
                    <SelectItem key={m.id} value={String(m.id)}>
                      {formatMaterial(m)}
                    </SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div className="space-y-1">
                <label htmlFor="receipt-line-qty" className="text-sm font-medium">
                  {messages.receipts.lines.addForm.quantity}
                </label>
                <Input
                  id="receipt-line-qty"
                  data-testid="receipt-line-add-qty"
                  inputMode="numeric"
                  value={addDraft.quantity}
                  onChange={(e) => setAddDraft((d) => ({ ...d, quantity: e.target.value }))}
                  placeholder="0"
                />
              </div>
              <div className="space-y-1">
                <label htmlFor="receipt-line-length" className="text-sm font-medium">
                  {messages.receipts.lines.addForm.lengthMm}
                </label>
                <Input
                  id="receipt-line-length"
                  data-testid="receipt-line-add-length"
                  inputMode="numeric"
                  value={addDraft.lengthMm}
                  onChange={(e) => setAddDraft((d) => ({ ...d, lengthMm: e.target.value }))}
                  placeholder="—"
                />
              </div>
            </div>
            <div className="space-y-1">
              <label htmlFor="receipt-line-weight" className="text-sm font-medium">
                {messages.receipts.lines.addForm.weightKg}
              </label>
              <Input
                id="receipt-line-weight"
                data-testid="receipt-line-add-weight"
                inputMode="decimal"
                value={addDraft.weightKg}
                onChange={(e) => setAddDraft((d) => ({ ...d, weightKg: e.target.value }))}
                placeholder="—"
              />
            </div>
            <div className="space-y-1">
              <label htmlFor="receipt-line-notes" className="text-sm font-medium">
                {messages.receipts.lines.addForm.notes}
              </label>
              <Input
                id="receipt-line-notes"
                data-testid="receipt-line-add-notes"
                value={addDraft.notes}
                onChange={(e) => setAddDraft((d) => ({ ...d, notes: e.target.value }))}
              />
            </div>
            {addError && (
              <p className="text-xs text-destructive" role="alert">
                {addError}
              </p>
            )}
          </div>
          <DialogFooter>
            <Button
              type="button"
              variant="ghost"
              onClick={resetAdd}
              disabled={addMutation.isPending}
            >
              {messages.receipts.lines.addForm.cancel}
            </Button>
            <Button
              type="button"
              onClick={() => void submitAdd()}
              disabled={addMutation.isPending}
              data-testid="receipt-line-add-submit"
            >
              {messages.receipts.lines.addForm.submit}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>

      {/* Delete confirm --------------------------------------------------- */}
      <Dialog
        open={deleteTarget !== null}
        onOpenChange={(o) => {
          if (!o) setDeleteTarget(null)
        }}
      >
        <DialogContent data-slot="receipt-line-delete-dialog">
          <DialogHeader>
            <DialogTitle>{messages.receipts.lines.confirmDelete.title}</DialogTitle>
            <DialogDescription>
              {deleteTarget
                ? messages.receipts.lines.confirmDelete.message.replace(
                    '{idx}',
                    String(deleteTarget.index),
                  )
                : ''}
            </DialogDescription>
          </DialogHeader>
          <DialogFooter>
            <Button
              type="button"
              variant="outline"
              onClick={() => setDeleteTarget(null)}
              disabled={deleteMutation.isPending}
            >
              {messages.receipts.lines.confirmDelete.cancel}
            </Button>
            <Button
              type="button"
              variant="destructive"
              onClick={() => void confirmDelete()}
              disabled={deleteMutation.isPending}
              data-testid="receipt-line-delete-confirm"
            >
              {messages.receipts.lines.confirmDelete.confirm}
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </section>
  )
}
