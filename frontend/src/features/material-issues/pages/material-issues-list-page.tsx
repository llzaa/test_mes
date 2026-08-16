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
import { workOrdersListQuery } from '@/features/work-orders/queries/work-orders-list-query'
import { formatApiError } from '@/lib/api/error'
import type { MaterialIssueOut } from '@/lib/api/generated/types.ts/materialIssueOut'
import { formatDate } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { useSuspenseQuery } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { useMemo } from 'react'
import { toast } from 'sonner'
import { useCreateMaterialIssueEmptyDraft } from '../mutations/use-material-issue-mutations'
import { materialIssuesGlobalListQuery } from '../queries/material-issue-queries'

/**
 * Global «Розхідний ордер на товар» list page (cross-WO read-only).
 *
 * Click navigates to the project-scoped WO detail page where the existing
 * material-issues section already supports the full create-and-post flow.
 *
 * Mockup reference: `MES Design System/ui_kits/mes-app/screens/documents/MaterialIssueNotes.jsx`.
 */
export function MaterialIssuesListPage() {
  const navigate = useNavigate()
  const createMut = useCreateMaterialIssueEmptyDraft()
  const { data: notes } = useSuspenseQuery(materialIssuesGlobalListQuery())
  const { data: projects } = useSuspenseQuery(projectsListQuery())
  const { data: users } = useSuspenseQuery(usersListQuery())
  const { data: warehouses } = useSuspenseQuery(warehousesListQuery())
  const { data: woPage } = useSuspenseQuery(workOrdersListQuery({ limit: 500, offset: 0 }))

  async function handleCreate() {
    try {
      const note = (await createMut.mutateAsync()) as unknown as { id: number }
      navigate({
        to: '/material-issues/$materialIssueId/',
        params: { materialIssueId: String(note.id) },
      } as unknown as Parameters<typeof navigate>[0])
    } catch (err) {
      toast.error(formatApiError(err))
    }
  }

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

  const warehouseByIdMap = useMemo(() => {
    const m = new Map<number, { code: string; name: string }>()
    for (const w of warehouses) m.set(w.id, { code: w.code, name: w.name })
    return m
  }, [warehouses])

  const columns: readonly DocColumn<MaterialIssueOut>[] = useMemo(
    () => [
      {
        key: 'number',
        label: messages.materialIssues.columns.number,
        render: (r) => <span className="font-mono font-semibold text-accent">{r.number}</span>,
      },
      {
        key: 'issue_date',
        label: messages.materialIssues.columns.issueDate,
        render: (r) => (
          <span className="font-mono text-text-secondary">
            {formatDate(new Date(r.issue_date))}
          </span>
        ),
      },
      {
        key: 'project',
        label: messages.materialIssues.columns.project,
        render: (r) => {
          const pid =
            r.project_id ??
            (r.work_order_id != null ? (woProjectMap.get(r.work_order_id) ?? null) : null)
          const p = pid != null ? projectByIdMap.get(pid) : undefined
          if (!p) return <span className="text-text-muted">—</span>
          return <ProjectInline id={p.code} name={p.name} />
        },
      },
      {
        key: 'wo',
        label: messages.materialIssues.columns.wo,
        render: (r) =>
          r.work_order_id != null ? <WoInline code={`WO-${r.work_order_id}`} /> : <WoNullInline />,
      },
      {
        key: 'sourceWarehouse',
        label: messages.materialIssues.columns.sourceWarehouse,
        render: (r) => {
          if (r.source_warehouse_id == null) {
            return <span className="text-text-muted">—</span>
          }
          const w = warehouseByIdMap.get(r.source_warehouse_id)
          if (!w) {
            return <span className="font-mono text-text-secondary">#{r.source_warehouse_id}</span>
          }
          return <span className="font-mono text-xs font-semibold text-accent">{w.code}</span>
        },
      },
      {
        key: 'storekeeper',
        label: messages.materialIssues.columns.storekeeper,
        render: (r) => {
          const u = userByIdMap.get(r.storekeeper_id)
          return <span className="font-mono text-text-secondary">{u?.tab_no ?? '—'}</span>
        },
      },
      {
        key: 'status',
        label: messages.materialIssues.columns.status,
        render: (r) => <DocStatusBadge status={(r.status as 'draft' | 'posted') ?? 'draft'} />,
      },
    ],
    [userByIdMap, woProjectMap, projectByIdMap, warehouseByIdMap],
  )

  return (
    <>
      <DocListPage<MaterialIssueOut & { id: number; status: 'draft' | 'posted' }>
        title={messages.materialIssues.title}
        createLabel={messages.materialIssues.create}
        onCreate={handleCreate}
        createDisabled={createMut.isPending}
        rows={
          notes as readonly (MaterialIssueOut & {
            id: number
            status: 'draft' | 'posted'
          })[]
        }
        columns={columns}
        projects={projects.map((p) => ({ id: p.id, code: p.code, name: p.name }))}
        rowProjectId={(r) =>
          r.project_id ??
          (r.work_order_id != null ? (woProjectMap.get(r.work_order_id) ?? null) : null)
        }
        rowTo={(r) => ({
          to: '/material-issues/$materialIssueId',
          params: { materialIssueId: String(r.id) },
        })}
        emptyTitle={messages.materialIssues.empty}
      />
    </>
  )
}
