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
import { workOrdersListQuery } from '@/features/work-orders/queries/work-orders-list-query'
import { formatApiError } from '@/lib/api/error'
import type { ProductionReportOut } from '@/lib/api/generated/types.ts/productionReportOut'
import { formatDate } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { useMemo } from 'react'
import { toast } from 'sonner'
import { useCreateProductionReportEmptyDraft } from '../mutations/use-production-report-mutations'
import { productionReportsGlobalListQuery } from '../queries/production-report-queries'

/**
 * Global «Звіт виробництва за зміну» list page (cross-WO read-only).
 *
 * Click navigates to the project-scoped WO detail page where the production-
 * reports section already supports add/edit/post (existing flow). Standalone
 * PR creation is impossible because every line FKs to a WorkOrderTaskLine.
 *
 * Mockup reference: `MES Design System/ui_kits/mes-app/screens/documents/ProductionReports.jsx`.
 */
export function ProductionReportsListPage() {
  const navigate = useNavigate()
  const createMut = useCreateProductionReportEmptyDraft()
  const { data: reports } = useSuspenseQuery(productionReportsGlobalListQuery())
  const { data: projects } = useSuspenseQuery(projectsListQuery())
  const { data: users } = useSuspenseQuery(usersListQuery())

  async function handleCreate() {
    try {
      const report = (await createMut.mutateAsync()) as unknown as { id: number }
      navigate({
        to: '/production-reports/$productionReportId/',
        params: { productionReportId: String(report.id) },
      } as unknown as Parameters<typeof navigate>[0])
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }
  const { data: woPage } = useSuspenseQuery(workOrdersListQuery({ limit: 500, offset: 0 }))

  const userByIdMap = useMemo(() => {
    const m = new Map<
      number,
      { full_name: string; last_name: string; first_name: string; tab_no: string }
    >()
    for (const u of users) m.set(u.id, u)
    return m
  }, [users])

  const woProjectMap = useMemo(() => {
    const m = new Map<number, number>()
    for (const w of woPage.items) m.set(w.id, w.project_id)
    return m
  }, [woPage])

  const projectByIdMap = useMemo(() => {
    const m = new Map<number, { code: string; name: string }>()
    for (const p of projects) m.set(p.id, { code: p.code, name: p.name })
    return m
  }, [projects])

  const columns: readonly DocColumn<ProductionReportOut>[] = useMemo(
    () => [
      {
        key: 'number',
        label: messages.productionReports.columns.number,
        render: (r) => <span className="font-mono font-semibold text-accent">{r.number}</span>,
      },
      {
        key: 'shift_date',
        label: messages.productionReports.columns.shiftDate,
        render: (r) => (
          <span className="font-mono text-text-secondary">
            {formatDate(new Date(r.shift_date))}
          </span>
        ),
      },
      {
        key: 'project',
        label: messages.productionReports.columns.project,
        render: (r) => {
          if (r.work_order_id == null) return <span className="text-text-muted">—</span>
          const pid = woProjectMap.get(r.work_order_id)
          const p = pid != null ? projectByIdMap.get(pid) : undefined
          if (!p) return <span className="text-text-muted">—</span>
          return <ProjectInline id={p.code} name={p.name} />
        },
      },
      {
        key: 'wo',
        label: messages.productionReports.columns.wo,
        render: (r) =>
          r.work_order_id ? <WoInline code={`WO-${r.work_order_id}`} /> : <WoNullInline />,
      },
      {
        key: 'worker',
        label: messages.productionReports.columns.worker,
        render: (r) => {
          const u = userByIdMap.get(r.created_by_id)
          return <span className="font-mono text-text-secondary">{u?.tab_no ?? '—'}</span>
        },
      },
      {
        key: 'status',
        label: messages.productionReports.columns.status,
        render: (r) => <DocStatusBadge status={(r.status as 'draft' | 'posted') ?? 'draft'} />,
      },
    ],
    [userByIdMap, woProjectMap, projectByIdMap],
  )

  return (
    <>
      <DocListPage<ProductionReportOut & { id: number; status: 'draft' | 'posted' }>
        title={messages.productionReports.title}
        createLabel={messages.productionReports.create}
        onCreate={handleCreate}
        createDisabled={createMut.isPending}
        rows={
          reports as readonly (ProductionReportOut & {
            id: number
            status: 'draft' | 'posted'
          })[]
        }
        columns={columns}
        projects={projects.map((p) => ({ id: p.id, code: p.code, name: p.name }))}
        rowProjectId={(r) =>
          r.work_order_id != null ? (woProjectMap.get(r.work_order_id) ?? null) : null
        }
        rowTo={(r) => ({
          to: '/production-reports/$productionReportId',
          params: { productionReportId: String(r.id) },
        })}
        emptyTitle={messages.productionReports.empty}
      />
    </>
  )
}
