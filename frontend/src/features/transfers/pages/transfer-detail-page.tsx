import {
  DocBanner,
  DocEditorShell,
  DocLineTable,
  DocLineTableHead,
  DocLinesEmpty,
  DocSection,
} from '@/components/documents'
import { Button } from '@/components/ui/button'
import { projectsListQuery } from '@/features/projects/queries/projects-query'
import { warehousesListQuery } from '@/features/references/warehouses/queries/warehouse-query'
import { formatApiError } from '@/lib/api/error'
import type { TransferLineIn } from '@/lib/api/generated/types.ts/transferLineIn'
import { formatDate } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { FileText, Info, Layers, PackageCheck, Pencil, Plus, Trash2 } from 'lucide-react'
import { useMemo, useState } from 'react'
import { toast } from 'sonner'
import { TransferForm } from '../components/transfer-form'
import { TransferLineEditorDialog } from '../components/transfer-line-editor'
import {
  useDeleteTransfer,
  usePatchTransfer,
  usePostTransfer,
  useUnpostTransfer,
} from '../mutations/use-transfer-mutations'
import { transferDetailQuery } from '../queries/transfer-query'

interface TransferDetailPageProps {
  transferId: number
}

const LINE_COLUMNS = [
  { key: 'idx', label: messages.transfers.lineColumns.number },
  { key: 'kind', label: messages.transfers.lineColumns.kind },
  { key: 'target', label: messages.transfers.lineColumns.target },
  { key: 'ownership', label: messages.transfers.lineColumns.ownership },
  { key: 'qty', label: messages.transfers.lineColumns.qty, align: 'right' as const },
  { key: 'notes', label: messages.transfers.lineColumns.notes },
]

/**
 * Transfer detail / edit page (Task 10 — warehouse-model plan).
 *
 * Header — inline-edit на blur через PATCH `/api/transfers/{id}`.
 * Рядки — модальний редактор (`TransferLineEditorDialog`) додає/редагує
 * рядок шляхом replace всього `lines` масиву (RHF replace-семантика).
 *
 * Status rail: DRAFT → Post; POSTED → Unpost. Видалення дозволено лише
 * для DRAFT (бекенд блокує POSTED — 409).
 */
export function TransferDetailPage({ transferId }: TransferDetailPageProps) {
  const navigate = useNavigate()
  const t = messages.transfers
  const { data: transfer } = useSuspenseQuery(transferDetailQuery(transferId))
  const { data: projects } = useSuspenseQuery(projectsListQuery())
  const { data: warehouses } = useSuspenseQuery(warehousesListQuery())

  const status = (transfer.status as 'draft' | 'posted') ?? 'draft'
  const readonly = status === 'posted'

  const patchMut = usePatchTransfer()
  const postMut = usePostTransfer()
  const unpostMut = useUnpostTransfer()
  const deleteMut = useDeleteTransfer()

  const lineCount = transfer.lines.length
  const canPost =
    transfer.source_warehouse_id != null &&
    transfer.destination_warehouse_id != null &&
    lineCount > 0

  const projectName = useMemo(() => {
    const map = new Map<number, string>()
    for (const p of projects) map.set(p.id, p.code)
    return map
  }, [projects])
  const destinationWarehouseCode = useMemo(
    () => warehouses.find((w) => w.id === transfer.destination_warehouse_id)?.code ?? '—',
    [warehouses, transfer.destination_warehouse_id],
  )
  const ownershipLabel = (originalProjectId: number | null) => {
    const from =
      originalProjectId != null
        ? (projectName.get(originalProjectId) ?? `#${originalProjectId}`)
        : t.fields.noProjectLabel
    const to =
      transfer.target_project_id != null
        ? (projectName.get(transfer.target_project_id) ?? `#${transfer.target_project_id}`)
        : t.fields.noProjectLabel
    return t.fields.ownershipMove(from, to)
  }

  const docId = transfer.number

  async function patch(payload: Record<string, unknown>) {
    try {
      await patchMut.mutateAsync({ transferId, data: payload as never })
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  async function handlePost() {
    try {
      await postMut.mutateAsync({ transferId })
      toast.success(`${docId} проведено`)
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  async function handleUnpost() {
    try {
      await unpostMut.mutateAsync({ transferId })
      toast.success(`${docId} розпроведено`)
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  async function handleDelete() {
    try {
      await deleteMut.mutateAsync({ transferId })
      toast.success(`Чернетку ${docId} видалено`)
      navigate({ to: '/transfers/' })
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  const [lineDialogOpen, setLineDialogOpen] = useState(false)
  const [editingIdx, setEditingIdx] = useState<number | null>(null)

  function wireLines(): TransferLineIn[] {
    return transfer.lines.map((l) => ({
      material_stock_lot_id: l.material_stock_lot_id,
      material_stock_item_id: l.material_stock_item_id,
      stock_item_id: l.stock_item_id,
      quantity: l.quantity,
      notes: l.notes,
    }))
  }

  function openAddLine() {
    setEditingIdx(null)
    setLineDialogOpen(true)
  }

  function openEditLine(idx: number) {
    setEditingIdx(idx)
    setLineDialogOpen(true)
  }

  async function submitLine(newLine: TransferLineIn) {
    const lines = wireLines()
    const next =
      editingIdx != null
        ? lines.map((l, i) => (i === editingIdx ? newLine : l))
        : [...lines, newLine]
    await patchMut.mutateAsync({ transferId, data: { lines: next } as never })
    setEditingIdx(null)
  }

  async function removeLine(idx: number) {
    const lines = wireLines()
    lines.splice(idx, 1)
    await patch({ lines })
  }

  return (
    <>
      <DocEditorShell
        docId={docId}
        status={status}
        codeBadge="T · ПЕРЕМІЩЕННЯ"
        backLabel={t.title}
        backTo={{ to: '/transfers/' }}
        subline={[
          { label: 'Дата', value: formatDate(new Date(transfer.transfer_date)), mono: true },
          ...(transfer.posted_at
            ? [{ label: 'Проведено', value: formatDate(new Date(transfer.posted_at)), mono: true }]
            : []),
        ]}
        statusRail={{
          unsaved: false,
          canPost,
          onSaveDraft: undefined,
          onPost: readonly ? undefined : handlePost,
          onUnpost: readonly ? handleUnpost : undefined,
          onDelete: !readonly ? handleDelete : undefined,
          printLabel: 'Друк T',
          isPending: {
            saveDraft: patchMut.isPending,
            post: postMut.isPending,
            unpost: unpostMut.isPending,
            delete: deleteMut.isPending,
          },
        }}
      >
        <div className="flex flex-col gap-3">
          {readonly && <DocBanner kind="info" icon={Info} message={t.posted} />}
          <DocSection
            title="Шапка"
            icon={FileText}
            collapsible
            defaultCollapsed={readonly}
            hint={readonly ? 'read-only — документ проведено' : t.cannotPostHint}
          >
            <TransferForm
              values={{
                source_warehouse_id: transfer.source_warehouse_id,
                destination_warehouse_id: transfer.destination_warehouse_id,
                target_project_id: transfer.target_project_id,
                transfer_date: transfer.transfer_date,
                notes: transfer.notes ?? '',
              }}
              onChange={(next) => {
                if ('source_warehouse_id' in next)
                  patch({ source_warehouse_id: next.source_warehouse_id })
                if ('destination_warehouse_id' in next)
                  patch({ destination_warehouse_id: next.destination_warehouse_id })
                if ('target_project_id' in next)
                  patch({ target_project_id: next.target_project_id })
                if ('transfer_date' in next) patch({ transfer_date: next.transfer_date })
                if ('notes' in next) patch({ notes: next.notes })
              }}
              disabled={readonly}
            />
          </DocSection>
          <DocSection
            title="Позиції переміщення"
            icon={PackageCheck}
            hint={`${lineCount} ${lineCount === 1 ? 'позиція' : 'позицій'} · списується/додається при проведенні`}
            right={
              !readonly && lineCount > 0 ? (
                <Button type="button" variant="ghost" size="sm" onClick={openAddLine}>
                  <Plus aria-hidden className="size-3" /> {t.actions.addLine}
                </Button>
              ) : null
            }
          >
            {lineCount === 0 ? (
              <DocLinesEmpty
                icon={Layers}
                title={t.emptyLines}
                body={t.emptyLinesBody}
                ctaLabel={t.actions.addLineCta}
                disabled={readonly || transfer.source_warehouse_id == null}
                onAdd={openAddLine}
              />
            ) : (
              <DocLineTable>
                <DocLineTableHead columns={LINE_COLUMNS} hasActions={!readonly} />
                <tbody>
                  {transfer.lines.map((line, idx) => {
                    const kind =
                      line.material_stock_lot_id != null
                        ? t.fields.kindLot
                        : line.material_stock_item_id != null
                          ? t.fields.kindRemnant
                          : t.fields.kindStockItem
                    const target =
                      line.material_stock_lot_id != null
                        ? `MSL#${line.material_stock_lot_id}`
                        : line.material_stock_item_id != null
                          ? `MSI#${line.material_stock_item_id}`
                          : `SI#${line.stock_item_id}`
                    return (
                      <tr key={line.id} className="border-t border-border-light">
                        <td className="px-3 py-2 font-mono text-[11px] text-text-muted">
                          {String(idx + 1).padStart(2, '0')}
                        </td>
                        <td className="px-3 py-2 text-xs text-text-primary">{kind}</td>
                        <td className="px-3 py-2 font-mono text-[11px] text-text-secondary">
                          {target}
                        </td>
                        <td className="px-3 py-2 text-[11px] text-text-secondary">
                          <span className="font-mono">
                            {ownershipLabel(line.original_project_id)}
                          </span>
                          <span className="ml-1 text-text-muted">@ {destinationWarehouseCode}</span>
                        </td>
                        <td className="px-3 py-2 text-right font-mono text-xs">{line.quantity}</td>
                        <td className="px-3 py-2 text-xs text-text-secondary">
                          {line.notes || <span className="italic text-text-muted">—</span>}
                        </td>
                        {!readonly && (
                          <td className="px-3 py-2 text-center">
                            <div className="inline-flex items-center gap-2">
                              <button
                                type="button"
                                onClick={() => openEditLine(idx)}
                                className="text-text-muted hover:text-text-primary"
                                aria-label={t.actions.editLine}
                              >
                                <Pencil className="size-3" aria-hidden />
                              </button>
                              <button
                                type="button"
                                onClick={() => void removeLine(idx)}
                                className="text-text-muted hover:text-destructive"
                                aria-label={t.actions.deleteLine}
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

      <TransferLineEditorDialog
        open={lineDialogOpen}
        onOpenChange={(open) => {
          setLineDialogOpen(open)
          if (!open) setEditingIdx(null)
        }}
        sourceWarehouseId={transfer.source_warehouse_id}
        editingIdx={editingIdx}
        initial={
          editingIdx != null
            ? {
                material_stock_lot_id: transfer.lines[editingIdx]?.material_stock_lot_id ?? null,
                material_stock_item_id: transfer.lines[editingIdx]?.material_stock_item_id ?? null,
                stock_item_id: transfer.lines[editingIdx]?.stock_item_id ?? null,
                quantity: transfer.lines[editingIdx]?.quantity ?? 1,
                notes: transfer.lines[editingIdx]?.notes ?? '',
              }
            : null
        }
        onSubmit={submitLine}
      />
    </>
  )
}
