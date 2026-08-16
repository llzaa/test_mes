import { DocFilterBar, ProjectFilter } from '@/components/documents'
import { EmptyState } from '@/components/ui/empty-state'
import { projectsListQuery } from '@/features/projects/queries/projects-query'
import type { WorkOrderOut } from '@/lib/api/generated/types.ts/workOrderOut'
import { formatDate } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { useSuspenseQuery } from '@tanstack/react-query'
import { Link, useNavigate } from '@tanstack/react-router'
import { Search } from 'lucide-react'
import { type ComponentProps, useMemo, useState } from 'react'
import { WoCreatePopover } from '../components/wo-create-popover'
import { WoStatusBadge } from '../components/wo-status-badge'
import { workOrdersListQuery } from '../queries/work-orders-list-query'

type LinkComponentProps = ComponentProps<typeof Link>

/**
 * Global «Наряди» list — cross-project work orders for the sidebar Документи
 * group. Backend `GET /api/work-orders?project_id=&status=` already supports
 * cross-project listing; this page just renders the list with a project +
 * status filter row (parity with MIN / PR / GR / SR global lists).
 *
 * Row click navigates to the existing project-scoped WO detail page —
 * `/projects/{projectId}/work-orders/{workOrderId}`. Create flow stays
 * project-scoped (WO needs a project context up-front).
 *
 * ADR-0004: WO is two-state (`draft ⇄ posted`). Same filter primitives /
 * table styling as MIN/PR/GR/SR; статус-колонка/пілси WO-specific via
 * `WoStatusBadge` (заводський лiгасі-snapshot — defensive).
 */

type WoStatusFilter = 'all' | 'draft' | 'posted'

const STATUS_KINDS: readonly WoStatusFilter[] = ['all', 'draft', 'posted']

const STATUS_LABELS: Record<WoStatusFilter, string> = {
  all: messages.documents.common.status.all,
  draft: messages.status.draft,
  posted: messages.status.posted,
}

export function WorkOrdersGlobalListPage() {
  const navigate = useNavigate()
  const [projectId, setProjectId] = useState<number | null>(null)
  const [statusF, setStatusF] = useState<WoStatusFilter>('all')

  const { data: page } = useSuspenseQuery(
    workOrdersListQuery({
      project_id: projectId ?? undefined,
      status: statusF === 'all' ? undefined : statusF,
      limit: 500,
      offset: 0,
    }),
  )
  const { data: projects } = useSuspenseQuery(projectsListQuery())

  const projectByIdMap = useMemo(() => {
    const m = new Map<number, { code: string; name: string }>()
    for (const p of projects) m.set(p.id, { code: p.code, name: p.name })
    return m
  }, [projects])

  const rows: readonly WorkOrderOut[] = page.items

  return (
    <>
      <div className="mx-auto max-w-[1280px] p-6" data-slot="doc-list-page">
        <div className="mb-4 flex items-start justify-between gap-4">
          <div>
            <h1 className="m-0 text-[24px] font-bold leading-tight tracking-tight text-text-primary">
              {messages.nav.workOrders}
            </h1>
            <p className="mt-1 text-xs text-text-secondary">
              <span className="font-mono tabular-nums font-semibold text-foreground">
                {rows.length}
              </span>{' '}
              з <span className="font-mono tabular-nums">{page.total}</span>{' '}
              {messages.workOrders.counterUnit}
            </p>
          </div>
          <WoCreatePopover
            projectId={projectId}
            onCreated={(wo) =>
              navigate({
                to: '/work-orders/$workOrderId/',
                params: { workOrderId: String(wo.id) },
              } as unknown as Parameters<typeof navigate>[0])
            }
          />
        </div>

        <DocFilterBar>
          <ProjectFilter
            value={projectId}
            onChange={setProjectId}
            projects={projects.map((p) => ({ id: p.id, code: p.code, name: p.name }))}
          />
          <StatusPills value={statusF} onChange={setStatusF} />
        </DocFilterBar>

        <div className="overflow-hidden rounded-lg border border-border bg-bg-card">
          {rows.length === 0 ? (
            <EmptyState
              icon={Search}
              title={messages.workOrders.empty}
              body={messages.documents.common.emptyBody}
            />
          ) : (
            <table className="w-full border-separate border-spacing-0 text-sm">
              <thead>
                <tr>
                  {[
                    messages.workOrders.columns.number,
                    messages.workOrders.columns.type,
                    messages.documents.common.projectLabel,
                    messages.workOrders.columns.workDate,
                    messages.workOrders.columns.status,
                  ].map((label) => (
                    <th
                      key={label}
                      scope="col"
                      className="border-b border-border-light bg-secondary px-4 py-3 text-left text-sm font-medium text-text-secondary"
                    >
                      {label}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((wo) => {
                  const proj = projectByIdMap.get(wo.project_id)
                  return (
                    <tr
                      key={wo.id}
                      className="transition-colors hover:bg-bg-row-hover"
                      data-slot="doc-list-row"
                    >
                      <td
                        className={cn(
                          'border-t border-border px-4 py-3 align-middle text-sm text-text-primary',
                        )}
                      >
                        <Link
                          {...({
                            to: '/work-orders/$workOrderId',
                            params: { workOrderId: String(wo.id) },
                          } as unknown as LinkComponentProps)}
                          className="block w-full font-mono font-semibold text-accent underline-offset-2 hover:underline focus-visible:underline"
                        >
                          {wo.number}
                        </Link>
                      </td>
                      <td className="border-t border-border px-4 py-3 align-middle text-sm text-text-secondary">
                        {wo.work_order_type}
                      </td>
                      <td className="border-t border-border px-4 py-3 align-middle text-sm text-text-secondary">
                        {proj ? (
                          <span className="inline-flex items-baseline gap-2">
                            <span className="font-mono text-xs font-semibold text-accent">
                              {proj.code}
                            </span>
                            <span className="text-xs text-text-secondary">{proj.name}</span>
                          </span>
                        ) : (
                          <span className="text-text-muted">—</span>
                        )}
                      </td>
                      <td className="border-t border-border px-4 py-3 align-middle text-sm text-text-secondary">
                        <span className="font-mono">{formatDate(new Date(wo.work_date))}</span>
                      </td>
                      <td className="border-t border-border px-4 py-3 align-middle text-sm text-text-primary">
                        <WoStatusBadge status={wo.status} />
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          )}
        </div>
      </div>
    </>
  )
}

function StatusPills({
  value,
  onChange,
}: {
  value: WoStatusFilter
  onChange: (v: WoStatusFilter) => void
}) {
  return (
    <div className="inline-flex items-center gap-2">
      <span className="text-[10px] font-semibold uppercase tracking-[0.1em] text-text-secondary">
        {messages.documents.common.statusLabel}
      </span>
      <div className="inline-flex overflow-hidden rounded-md border border-border-light">
        {STATUS_KINDS.map((k, i) => {
          const active = value === k
          return (
            <button
              key={k}
              type="button"
              onClick={() => onChange(k)}
              data-active={active ? 'true' : 'false'}
              className={cn(
                'cursor-pointer border-0 px-3 py-[5px] font-sans text-[11.5px] transition-colors',
                i < STATUS_KINDS.length - 1 && 'border-r border-border-light',
                active
                  ? 'bg-accent font-semibold text-accent-fg [box-shadow:0_0_8px_rgba(174,234,0,0.4)]'
                  : 'bg-bg-card font-medium text-text-secondary hover:text-text-primary',
              )}
            >
              {STATUS_LABELS[k]}
            </button>
          )
        })}
      </div>
    </div>
  )
}
