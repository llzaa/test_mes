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
import { woMaterialIssuesQuery } from '@/features/work-orders/queries/phase12-queries'
import { ApiError } from '@/lib/api/error'
import { appsWorkordersApiCreateMaterialIssueEmptyDraft } from '@/lib/api/generated/endpoints'
import { formatDateOnly } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'

/**
 * Накладні на видачу (MIN), пов'язані з WO. Read-only summary list.
 *
 * Дії: клік «Відкрити» → перехід на global MIN editor `/material-issues/$id`,
 * де живуть unpost / редагування / видалення.
 *
 * Кнопка створення (тільки POSTED WO) → POST /material-issues/drafts/ з
 * `{work_order_id, autofill_from_wo:true}` → бекенд auto-fill з diff
 * (WO.issue_lines − posted MIN.lines).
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

export function WoMaterialIssuesSection({ projectId, workOrderId, woStatus }: Props) {
  const queryClient = useQueryClient()
  const queryKey = woMaterialIssuesQuery(projectId, workOrderId).queryKey
  const { data } = useSuspenseQuery(woMaterialIssuesQuery(projectId, workOrderId))
  const { data: users } = useSuspenseQuery(usersListQuery())
  const labels = messages.workOrders.materialIssuesList

  const userById = new Map(users.map((u) => [u.id, u]))

  const createQuick = useMutation({
    mutationFn: () =>
      appsWorkordersApiCreateMaterialIssueEmptyDraft({
        work_order_id: workOrderId,
        autofill_from_wo: true,
      }),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey })
      toast.success(messages.workOrders.quickCreate.minCreated)
    },
    onError: (err) => {
      if (err instanceof ApiError) {
        const nonField = err.nonFieldErrors[0]
        toast.error(nonField ?? messages.workOrders.quickCreate.minError)
      } else {
        toast.error(messages.workOrders.quickCreate.minError)
      }
    },
  })

  const canCreate = woStatus === 'posted'

  const header = (
    <div className="flex items-center justify-between px-1">
      <h3 className="text-sm font-medium leading-tight">
        {messages.workOrders.sections.materialIssues}
      </h3>
      {canCreate && (
        <Button
          type="button"
          size="sm"
          variant="secondary"
          disabled={createQuick.isPending}
          onClick={() => createQuick.mutate()}
          data-testid="min-quick-create-trigger"
        >
          {messages.workOrders.quickCreate.minLabel}
        </Button>
      )}
    </div>
  )

  if (data.length === 0) {
    return (
      <section className="space-y-2" data-slot="wo-material-issues-section">
        {header}
        <p className="rounded-md border border-dashed border-border bg-card px-3 py-6 text-center text-sm text-muted-foreground">
          {labels.empty}
        </p>
      </section>
    )
  }

  return (
    <section className="space-y-2" data-slot="wo-material-issues-section">
      {header}
      <div className="rounded-md border border-border bg-card">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{labels.columns.number}</TableHead>
              <TableHead>{labels.columns.date}</TableHead>
              <TableHead>{labels.columns.recipient}</TableHead>
              <TableHead>{labels.columns.status}</TableHead>
              <TableHead className="text-right">{labels.columns.actions}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.map((n) => {
              const recipient = userById.get(n.recipient_id)
              const statusKey = n.status === 'posted' ? 'posted' : 'draft'
              return (
                <TableRow key={n.id}>
                  <TableCell className="font-mono">{n.number}</TableCell>
                  <TableCell>{formatDateOnly(new Date(n.issue_date))}</TableCell>
                  <TableCell>{formatUser(recipient)}</TableCell>
                  <TableCell>
                    <Badge variant="outline">{messages.status[statusKey]}</Badge>
                  </TableCell>
                  <TableCell className="text-right">
                    <Button asChild type="button" size="sm" variant="ghost">
                      <Link
                        {...({
                          to: '/material-issues/$materialIssueId',
                          params: { materialIssueId: String(n.id) },
                        } as unknown as React.ComponentProps<typeof Link>)}
                        data-testid={`min-open-${n.id}`}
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
    </section>
  )
}
