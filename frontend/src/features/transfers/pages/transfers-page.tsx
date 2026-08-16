import { type DocColumn, DocListPage, DocStatusBadge } from '@/components/documents'
import { warehousesListQuery } from '@/features/references/warehouses/queries/warehouse-query'
import { formatApiError } from '@/lib/api/error'
import type { TransferOut } from '@/lib/api/generated/types.ts/transferOut'
import { formatDate } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { useMemo } from 'react'
import { toast } from 'sonner'
import { useCreateEmptyTransfer } from '../mutations/use-transfer-mutations'
import { transfersListQuery } from '../queries/transfer-query'

/**
 * Global Transfer list page (Task 10 — warehouse-model plan).
 *
 * Create (ADR-0006 UX): один клік → порожній DRAFT через `POST /api/transfers/drafts/`
 * → одразу детальний редактор (як MIN/GR). Без проміжної форми-шапки.
 */
export function TransfersPage() {
  const navigate = useNavigate()
  const createEmpty = useCreateEmptyTransfer()
  const { data: transfers } = useSuspenseQuery(transfersListQuery())
  const { data: warehouses } = useSuspenseQuery(warehousesListQuery())

  const warehouseById = useMemo(() => {
    const m = new Map<number, { id: number; code: string; name: string }>()
    for (const w of warehouses) m.set(w.id, w)
    return m
  }, [warehouses])

  const columns: readonly DocColumn<TransferOut>[] = useMemo(
    () => [
      {
        key: 'number',
        label: messages.transfers.columns.number,
        render: (r) => <span className="font-mono font-semibold text-accent">{r.number}</span>,
      },
      {
        key: 'transfer_date',
        label: messages.transfers.columns.transferDate,
        render: (r) => (
          <span className="font-mono text-text-secondary">
            {formatDate(new Date(r.transfer_date))}
          </span>
        ),
      },
      {
        key: 'source',
        label: messages.transfers.columns.sourceWarehouse,
        render: (r) => {
          const w = r.source_warehouse_id != null ? warehouseById.get(r.source_warehouse_id) : null
          return w ? (
            <span className="font-mono text-xs font-semibold text-accent">{w.code}</span>
          ) : (
            <span className="font-mono text-text-secondary">—</span>
          )
        },
      },
      {
        key: 'dest',
        label: messages.transfers.columns.destinationWarehouse,
        render: (r) => {
          const w =
            r.destination_warehouse_id != null
              ? warehouseById.get(r.destination_warehouse_id)
              : null
          return w ? (
            <span className="font-mono text-xs font-semibold text-accent">{w.code}</span>
          ) : (
            <span className="font-mono text-text-secondary">—</span>
          )
        },
      },
      {
        key: 'lines',
        label: messages.transfers.columns.lines,
        render: (r) => (
          <span className="font-mono text-xs text-text-secondary">{r.lines?.length ?? 0}</span>
        ),
      },
      {
        key: 'status',
        label: messages.transfers.columns.status,
        render: (r) => <DocStatusBadge status={(r.status as 'draft' | 'posted') ?? 'draft'} />,
      },
    ],
    [warehouseById],
  )

  return (
    <>
      <DocListPage<TransferOut & { id: number; status: 'draft' | 'posted' }>
        title={messages.transfers.title}
        createLabel={messages.transfers.create}
        onCreate={async () => {
          try {
            const created = await createEmpty.mutateAsync()
            navigate({
              to: '/transfers/$transferId',
              params: { transferId: String(created.id) },
            } as unknown as Parameters<typeof navigate>[0])
          } catch (err) {
            toast.error(formatApiError(err))
          }
        }}
        rows={
          transfers as readonly (TransferOut & {
            id: number
            status: 'draft' | 'posted'
          })[]
        }
        columns={columns}
        rowTo={(r) => ({
          to: '/transfers/$transferId',
          params: { transferId: String(r.id) },
        })}
        emptyTitle={messages.transfers.empty}
      />
    </>
  )
}
