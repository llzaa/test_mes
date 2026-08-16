import { type DocColumn, DocListPage, DocStatusBadge, ProjectInline } from '@/components/documents'
import { projectsListQuery } from '@/features/projects/queries/projects-query'
import { useCreateReceiptEmptyDraft } from '@/features/receipts/hooks/use-create-receipt-empty-draft'
import { warehousesListQuery } from '@/features/references/warehouses/queries/warehouse-query'
import { formatApiError } from '@/lib/api/error'
import type { StockReceiptOut } from '@/lib/api/generated/types.ts/stockReceiptOut'
import { formatDate } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { useMemo } from 'react'
import { toast } from 'sonner'
import { stockReceiptsGlobalListQuery } from '../queries/stock-receipt-queries'

/**
 * Global "Прибуткові накладні" list page (staff-only).
 *
 * Reference: mockup `screens/documents/StockReceipts.jsx` — same shell as
 * GR / MIN / PR. Rows navigate to the project-scoped detail page (existing
 * `/projects/$projectId/receipts/$stockReceiptId` editor) until a global editor
 * is wired in Phase C.2.
 */
export function StockReceiptsListPage() {
  const navigate = useNavigate()
  const createMut = useCreateReceiptEmptyDraft()
  const { data: receipts } = useSuspenseQuery(stockReceiptsGlobalListQuery())
  const { data: projects } = useSuspenseQuery(projectsListQuery())
  const { data: warehouses } = useSuspenseQuery(warehousesListQuery())

  async function handleCreate() {
    try {
      const sr = (await createMut.mutateAsync()) as unknown as { id: number }
      navigate({
        to: '/stock-receipts/$stockReceiptId/',
        params: { stockReceiptId: String(sr.id) },
      } as unknown as Parameters<typeof navigate>[0])
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  const projectByIdMap = useMemo(() => {
    const map = new Map<number, { id: number; code: string; name: string }>()
    for (const p of projects) map.set(p.id, p)
    return map
  }, [projects])

  const warehouseByIdMap = useMemo(() => {
    const map = new Map<number, { id: number; code: string; name: string }>()
    for (const w of warehouses) map.set(w.id, w)
    return map
  }, [warehouses])

  const columns: readonly DocColumn<StockReceiptOut>[] = useMemo(
    () => [
      {
        key: 'number',
        label: messages.stockReceipts.columns.number,
        render: (r) => (
          <span className="font-mono font-semibold text-accent">
            R-{String(r.id).padStart(4, '0')}
          </span>
        ),
      },
      {
        key: 'created_at',
        label: messages.stockReceipts.columns.createdAt,
        render: (r) => (
          <span className="font-mono text-text-secondary">
            {formatDate(new Date(r.created_at))}
          </span>
        ),
      },
      {
        key: 'project',
        label: messages.stockReceipts.columns.project,
        render: (r) => {
          const p = r.project_id != null ? projectByIdMap.get(r.project_id) : undefined
          return <ProjectInline id={p?.code ?? null} name={p?.name} />
        },
      },
      {
        key: 'destination_warehouse',
        label: messages.stockReceipts.columns.destinationWarehouse,
        render: (r) => {
          const w =
            r.destination_warehouse_id != null
              ? warehouseByIdMap.get(r.destination_warehouse_id)
              : undefined
          return w ? (
            <span className="font-mono text-xs font-semibold text-accent">{w.code}</span>
          ) : (
            <span className="text-text-muted">—</span>
          )
        },
      },
      {
        key: 'title',
        label: messages.stockReceipts.columns.title,
        render: (r) => (
          <span className="text-text-primary">
            {r.title || <span className="text-text-muted">—</span>}
          </span>
        ),
      },
      {
        key: 'status',
        label: messages.stockReceipts.columns.status,
        render: (r) => <DocStatusBadge status={(r.status as 'draft' | 'posted') ?? 'draft'} />,
      },
    ],
    [projectByIdMap, warehouseByIdMap],
  )

  return (
    <>
      <DocListPage<StockReceiptOut & { id: number; status: 'draft' | 'posted' }>
        title={messages.stockReceipts.title}
        createLabel={messages.stockReceipts.create}
        onCreate={handleCreate}
        createDisabled={createMut.isPending}
        rows={
          receipts as readonly (StockReceiptOut & {
            id: number
            status: 'draft' | 'posted'
          })[]
        }
        columns={columns}
        projects={projects.map((p) => ({ id: p.id, code: p.code, name: p.name }))}
        rowProjectId={(r) => r.project_id ?? null}
        rowTo={(r) => ({
          to: '/stock-receipts/$stockReceiptId',
          params: { stockReceiptId: String(r.id) },
        })}
        emptyTitle={messages.stockReceipts.empty}
      />
    </>
  )
}
