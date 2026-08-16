import {
  type DocColumn,
  DocListPage,
  DocStatusBadge,
  ProjectInline,
  WoInline,
  WoNullInline,
} from '@/components/documents'
import { projectsListQuery } from '@/features/projects/queries/projects-query'
import { usersListQuery } from '@/features/references/users/users-query'
import { warehousesListQuery } from '@/features/references/warehouses/queries/warehouse-query'
import { formatApiError } from '@/lib/api/error'
import type { GoodsReceiptOut } from '@/lib/api/generated/types.ts/goodsReceiptOut'
import { formatDate } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { useMemo } from 'react'
import { toast } from 'sonner'
import { useCreateGoodsReceiptEmptyDraft } from '../mutations/use-goods-receipt-mutations'
import { goodsReceiptsListQuery } from '../queries/goods-receipt-queries'

/**
 * Global "Прихідний ордер на товар" list page (staff-only).
 *
 * Visual reference: `MES Design System/ui_kits/mes-app/screens/documents/GoodsReceipts.jsx`
 * Status filter never includes `cancelled` — documents are reversed via
 * `unpost`, not terminally cancelled (AGENTS.md rule 11).
 */
export function GoodsReceiptsListPage() {
  const navigate = useNavigate()
  const createMut = useCreateGoodsReceiptEmptyDraft()
  const { data: receipts } = useSuspenseQuery(goodsReceiptsListQuery())
  const { data: projects } = useSuspenseQuery(projectsListQuery())
  const { data: users } = useSuspenseQuery(usersListQuery())
  const { data: warehouses } = useSuspenseQuery(warehousesListQuery())

  async function handleCreate() {
    try {
      const gr = (await createMut.mutateAsync()) as unknown as { id: number }
      navigate({
        to: '/goods-receipts/$goodsReceiptId/',
        params: { goodsReceiptId: String(gr.id) },
      } as unknown as Parameters<typeof navigate>[0])
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

  const projectByIdMap = useMemo(() => {
    const m = new Map<number, { id: number; code: string; name: string }>()
    for (const p of projects) m.set(p.id, p)
    return m
  }, [projects])

  const userByIdMap = useMemo(() => {
    const m = new Map<number, { tab_no: string }>()
    for (const u of users) m.set(u.id, { tab_no: u.tab_no })
    return m
  }, [users])

  const warehouseByIdMap = useMemo(() => {
    const m = new Map<number, { code: string; name: string }>()
    for (const w of warehouses) m.set(w.id, { code: w.code, name: w.name })
    return m
  }, [warehouses])

  const m = messages.goodsReceipts

  const columns: readonly DocColumn<GoodsReceiptOut>[] = useMemo(
    () => [
      {
        key: 'number',
        label: '№',
        render: (r) => <span className="font-mono font-semibold text-accent">{r.number}</span>,
      },
      {
        key: 'date',
        label: m.columns.date,
        render: (r) => (
          <span className="font-mono text-text-secondary">
            {formatDate(new Date(r.receipt_date))}
          </span>
        ),
      },
      {
        key: 'project',
        label: m.columns.project,
        render: (r) => {
          const p = r.project_id != null ? projectByIdMap.get(r.project_id) : undefined
          if (!p) return <span className="text-text-muted">—</span>
          return <ProjectInline id={p.code} name={p.name} />
        },
      },
      {
        key: 'wo',
        label: 'Наряд на роботу порізки довгомірів',
        render: (r) =>
          r.work_order_id ? <WoInline code={`WO-${r.work_order_id}`} /> : <WoNullInline />,
      },
      {
        key: 'warehouse',
        label: 'Склад',
        render: (r) => {
          if (r.destination_warehouse_id == null) {
            return <span className="text-text-muted">—</span>
          }
          const w = warehouseByIdMap.get(r.destination_warehouse_id)
          return (
            <span className="font-mono text-text-secondary">
              {w?.code ?? `#${r.destination_warehouse_id}`}
            </span>
          )
        },
      },
      {
        key: 'storekeeper',
        label: 'Прийняв',
        render: (r) => {
          const u = userByIdMap.get(r.storekeeper_id)
          return <span className="font-mono text-text-secondary">{u?.tab_no ?? '—'}</span>
        },
      },
      {
        key: 'status',
        label: m.columns.status,
        render: (r) => <DocStatusBadge status={(r.status as 'draft' | 'posted') ?? 'draft'} />,
      },
    ],
    [m, projectByIdMap, userByIdMap, warehouseByIdMap],
  )

  return (
    <>
      <DocListPage<GoodsReceiptOut & { id: number; status: 'draft' | 'posted' }>
        title={m.title}
        createLabel={m.create}
        onCreate={handleCreate}
        createDisabled={createMut.isPending}
        rows={receipts as readonly (GoodsReceiptOut & { id: number; status: 'draft' | 'posted' })[]}
        columns={columns}
        projects={projects.map((p) => ({ id: p.id, code: p.code, name: p.name }))}
        rowProjectId={(r) => r.project_id ?? null}
        rowTo={(r) => ({
          to: '/goods-receipts/$goodsReceiptId/',
          params: { goodsReceiptId: String(r.id) },
        })}
        emptyTitle={m.empty}
      />
    </>
  )
}
