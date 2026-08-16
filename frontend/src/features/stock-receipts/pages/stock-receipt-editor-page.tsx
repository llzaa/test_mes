import { DocBanner, DocEditorShell, DocField, DocSection } from '@/components/documents'
import { Input } from '@/components/ui/input'
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from '@/components/ui/select'
import { projectsListQuery } from '@/features/projects/queries/projects-query'
import { ReceiptLinesTable } from '@/features/receipts/components/receipt-lines-table'
import { useDeleteReceipt } from '@/features/receipts/hooks/use-delete-receipt'
import { usePostReceipt } from '@/features/receipts/hooks/use-post-receipt'
import { useUnpostReceipt } from '@/features/receipts/hooks/use-unpost-receipt'
import { useUpdateReceipt } from '@/features/receipts/hooks/use-update-receipt'
import { receiptDetailQuery } from '@/features/receipts/queries/receipt-detail-query'
import { materialCatalogQuery } from '@/features/references/queries/material-catalog-query'
import { DestinationWarehouseSelect } from '@/features/references/warehouses/components/destination-warehouse-select'
import { warehousesListQuery } from '@/features/references/warehouses/queries/warehouse-query'
import { formatApiError } from '@/lib/api/error'
import { formatDate } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { useQuery, useSuspenseQuery } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { FileText, Info, Truck } from 'lucide-react'
import { useState } from 'react'
import { toast } from 'sonner'

interface StockReceiptEditorPageProps {
  stockReceiptId: number
}

/**
 * SR editor — mockup parity (Phase 13). Створюється через
 * `POST /api/stock-receipts/drafts/` (empty body); editor PATCH-ить header
 * на blur. Lines використовують existing `<ReceiptLinesTable>`.
 *
 * Mockup: `MES Design System/ui_kits/mes-app/screens/documents/StockReceipts.jsx`.
 */
export function StockReceiptEditorPage({ stockReceiptId }: StockReceiptEditorPageProps) {
  const navigate = useNavigate()
  const { data: receipt } = useSuspenseQuery(receiptDetailQuery(stockReceiptId))
  const { data: projects } = useSuspenseQuery(projectsListQuery())
  const { data: warehouses } = useSuspenseQuery(warehousesListQuery())
  // Materials catalog потрібний для ReceiptLinesTable; завантажуємо лише коли project виставлено.
  const _matCatalog = useQuery({
    ...materialCatalogQuery(receipt.project_id ?? 0),
    enabled: receipt.project_id != null,
  })

  const status = (receipt.status as 'draft' | 'posted') ?? 'draft'
  const readonly = status === 'posted'

  const update = useUpdateReceipt(receipt.id, receipt.project_id ?? 0)
  const postMut = usePostReceipt(receipt.id, receipt.project_id ?? 0)
  const unpostMut = useUnpostReceipt(receipt.id, receipt.project_id ?? 0)
  const deleteMut = useDeleteReceipt(receipt.id, receipt.project_id ?? 0)

  const project = projects.find((p) => p.id === receipt.project_id)
  const destinationWarehouse = warehouses.find((w) => w.id === receipt.destination_warehouse_id)
  const docId = receipt.number || `R-${String(receipt.id).padStart(4, '0')}`
  const lineCount = receipt.lines.length
  const canPost =
    receipt.project_id != null && receipt.destination_warehouse_id != null && lineCount > 0

  async function patch(payload: Partial<Record<string, unknown>>) {
    try {
      await update.mutateAsync({ stockReceiptId: receipt.id, data: payload as never })
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  async function handlePost() {
    try {
      await postMut.mutateAsync({ stockReceiptId: receipt.id })
      toast.success(`${docId} проведено`)
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  async function handleUnpost() {
    try {
      await unpostMut.mutateAsync({ stockReceiptId: receipt.id })
      toast.success(`${docId} розпроведено`)
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  async function handleDelete() {
    try {
      await deleteMut.mutateAsync({ stockReceiptId: receipt.id })
      toast.success('Чернетку видалено')
      navigate({ to: '/stock-receipts/' })
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  return (
    <>
      <DocEditorShell
        docId={docId}
        status={status}
        codeBadge="SR · ПРИБУТКОВА НАКЛАДНА"
        backLabel={messages.stockReceipts.title}
        backTo={{ to: '/stock-receipts/' }}
        subline={[
          {
            label: 'Проєкт',
            value: project?.code ?? 'Без проєкту',
            mono: !!project,
          },
          {
            label: 'Склад',
            value: destinationWarehouse?.code ?? 'Не обрано',
            mono: !!destinationWarehouse,
          },
          { label: 'Дата', value: formatDate(new Date(receipt.created_at)), mono: true },
          ...(receipt.posted_at
            ? [{ label: 'Проведено', value: formatDate(new Date(receipt.posted_at)), mono: true }]
            : []),
          ...(receipt.total_weight_kg
            ? [{ label: 'Вага', value: `${receipt.total_weight_kg} кг`, mono: true }]
            : []),
        ]}
        statusRail={{
          unsaved: false,
          canPost,
          onPost: readonly ? undefined : handlePost,
          onUnpost: readonly ? handleUnpost : undefined,
          onDelete: status === 'draft' ? handleDelete : undefined,
          printLabel: 'Друк накладної',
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
            hint={readonly ? 'read-only — документ проведено' : 'Заповніть, щоб провести прихід'}
          >
            <div className="grid grid-cols-3 gap-3 p-3.5">
              <DocField label="Проєкт" required hint="Обовʼязковий перед проведенням накладної">
                <Select
                  value={receipt.project_id != null ? String(receipt.project_id) : '__null__'}
                  onValueChange={(v) => patch({ project_id: v === '__null__' ? null : Number(v) })}
                  disabled={readonly}
                >
                  <SelectTrigger size="sm" className="w-full">
                    <SelectValue placeholder="Оберіть проєкт…" />
                  </SelectTrigger>
                  <SelectContent>
                    <SelectItem value="__null__">
                      <span className="text-xs italic text-text-muted">Без проєкту</span>
                    </SelectItem>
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
                label={messages.stockReceipts.fields.destinationWarehouse}
                required
                hint={messages.stockReceipts.fields.destinationWarehouseHint}
              >
                <DestinationWarehouseSelect
                  value={receipt.destination_warehouse_id ?? null}
                  onChange={(v) => patch({ destination_warehouse_id: v })}
                  disabled={readonly}
                />
              </DocField>

              <DocField label="Назва" hint="Коротка назва партії">
                <TextField
                  value={receipt.title ?? ''}
                  placeholder="напр. Прокат + електроди"
                  disabled={readonly}
                  onCommit={(v) => patch({ title: v })}
                />
              </DocField>

              <DocField label="№ документа">
                <TextField
                  value={receipt.document_number ?? ''}
                  placeholder="напр. ПН-002"
                  disabled={readonly}
                  onCommit={(v) => patch({ document_number: v })}
                />
              </DocField>

              <DocField label="Примітки" span={3}>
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
            title="Позиції накладної"
            icon={Truck}
            hint={`${lineCount} ${lineCount === 1 ? 'позиція' : 'позицій'} · додається на склад при проведенні (WAREHOUSE IN)`}
          >
            <ReceiptLinesTable receipt={receipt} projectId={receipt.project_id ?? 0} />
          </DocSection>
        </div>
      </DocEditorShell>
    </>
  )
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
