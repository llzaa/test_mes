import { useMutation, useQueryClient, useSuspenseQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'
import { toast } from 'sonner'

import { Badge } from '@/components/ui/badge'
import { Button } from '@/components/ui/button'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { usersListQuery } from '@/features/references/users/users-query'
import { woProductionReportsQuery } from '@/features/work-orders/queries/phase12-queries'
import { ApiError } from '@/lib/api/error'
import { appsWorkordersApiCreateProductionReportEmptyDraft } from '@/lib/api/generated/endpoints'
import { messages } from '@/lib/i18n/messages'

/**
 * Виробничі звіти для WO. Read-only summary list.
 *
 * Кнопка створення (тільки POSTED WO) → POST /production-reports/drafts/ з
 * `{work_order_id, autofill_from_wo:true}` → бекенд auto-fill: 1 row per
 * task_line, qty=0. Користувач відкриває редактор для заповнення.
 */
interface Props {
  projectId: number
  workOrderId: number
  woStatus: string
}

function formatUser(
  u: { full_name?: string; first_name?: string; last_name?: string; tab_no?: string } | undefined,
): string {
  if (!u) return '—'
  if (u.full_name?.trim()) return u.full_name
  const composed = `${u.last_name ?? ''} ${u.first_name ?? ''}`.trim()
  if (composed) return composed
  return u.tab_no ?? '—'
}

export function WoProductionReportsSection({ projectId, workOrderId, woStatus }: Props) {
  const queryClient = useQueryClient()
  const queryKey = woProductionReportsQuery(projectId, workOrderId).queryKey
  const { data } = useSuspenseQuery(woProductionReportsQuery(projectId, workOrderId))
  const { data: users } = useSuspenseQuery(usersListQuery())
  const labels = messages.workOrders.productionReport

  const userById = new Map(users.map((u) => [u.id, u]))

  const createQuick = useMutation({
    mutationFn: () =>
      appsWorkordersApiCreateProductionReportEmptyDraft({
        work_order_id: workOrderId,
        autofill_from_wo: true,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey })
      toast.success(messages.workOrders.quickCreate.prCreated)
    },
    onError: (err) => {
      if (err instanceof ApiError) {
        const nonField = err.nonFieldErrors[0]
        toast.error(nonField ?? messages.workOrders.quickCreate.prError)
      } else {
        toast.error(messages.workOrders.quickCreate.prError)
      }
    },
  })

  const canCreate = woStatus === 'posted'

  return (
    <section className="space-y-2" data-slot="wo-production-reports-section">
      <div className="flex items-center justify-between px-1">
        <h3 className="text-sm font-medium leading-tight">
          {messages.workOrders.sections.productionReports}
        </h3>
        {canCreate && (
          <Button
            type="button"
            size="sm"
            variant="secondary"
            disabled={createQuick.isPending}
            onClick={() => createQuick.mutate()}
            data-testid="pr-quick-create-trigger"
          >
            {messages.workOrders.quickCreate.prLabel}
          </Button>
        )}
      </div>
      {data.length === 0 ? (
        <p className="px-3 py-6 text-center text-sm text-muted-foreground rounded-md border border-dashed border-border bg-card">
          {labels.empty}
        </p>
      ) : (
        <div className="rounded-md border border-border bg-card">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>{labels.columns.number}</TableHead>
                <TableHead>{labels.columns.shiftDate}</TableHead>
                <TableHead>{labels.columns.author}</TableHead>
                <TableHead>{labels.columns.status}</TableHead>
                <TableHead className="text-right">{labels.columns.actions}</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.map((r) => {
                const author = userById.get(r.created_by_id)
                const statusKey = r.status === 'posted' ? 'posted' : 'draft'
                return (
                  <TableRow key={r.id}>
                    <TableCell className="font-mono">{r.number}</TableCell>
                    <TableCell>{r.shift_date}</TableCell>
                    <TableCell>{formatUser(author)}</TableCell>
                    <TableCell>
                      <Badge variant="outline">{messages.status[statusKey]}</Badge>
                    </TableCell>
                    <TableCell className="text-right">
                      <Button asChild type="button" size="sm" variant="ghost">
                        <Link
                          {...({
                            to: '/production-reports/$productionReportId',
                            params: { productionReportId: String(r.id) },
                          } as unknown as React.ComponentProps<typeof Link>)}
                          data-testid={`pr-open-${r.id}`}
                        >
                          {labels.open}
                        </Link>
                      </Button>
                    </TableCell>
                  </TableRow>
                )
              })}
            </TableBody>
          </Table>
        </div>
      )}
    </section>
  )
}
