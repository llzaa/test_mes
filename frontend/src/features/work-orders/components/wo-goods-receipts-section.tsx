import { useSuspenseQuery } from '@tanstack/react-query'
import { Link } from '@tanstack/react-router'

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
import { woGoodsReceiptsQuery } from '@/features/work-orders/queries/phase12-queries'
import { formatDateOnly } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'

/**
 * Накладні на прийом (GR), пов'язані з WO. Read-only summary list — дзеркало
 * `WoMaterialIssuesSection`, але для прийому готових деталей з цеху.
 *
 * Дії: клік «Відкрити» → перехід на global GR editor `/goods-receipts/$id`.
 */
interface Props {
  workOrderId: number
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

export function WoGoodsReceiptsSection({ workOrderId }: Props) {
  const { data } = useSuspenseQuery(woGoodsReceiptsQuery(workOrderId))
  const { data: users } = useSuspenseQuery(usersListQuery())
  const labels = messages.workOrders.goodsReceiptsList

  const userById = new Map(users.map((u) => [u.id, u]))

  if (data.length === 0) {
    return (
      <section className="space-y-2" data-slot="wo-goods-receipts-section">
        <h3 className="text-sm font-medium leading-tight px-1">
          {messages.workOrders.sections.goodsReceipts}
        </h3>
        <p className="rounded-md border border-dashed border-border bg-card px-3 py-6 text-center text-sm text-muted-foreground">
          {labels.empty}
        </p>
      </section>
    )
  }

  return (
    <section className="space-y-2" data-slot="wo-goods-receipts-section">
      <h3 className="text-sm font-medium leading-tight px-1">
        {messages.workOrders.sections.goodsReceipts}
      </h3>
      <div className="rounded-md border border-border bg-card">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>{labels.columns.number}</TableHead>
              <TableHead>{labels.columns.date}</TableHead>
              <TableHead>{labels.columns.storekeeper}</TableHead>
              <TableHead>{labels.columns.status}</TableHead>
              <TableHead className="text-right">{labels.columns.actions}</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.map((gr) => {
              const storekeeper = userById.get(gr.storekeeper_id)
              const statusKey = gr.status === 'posted' ? 'posted' : 'draft'
              return (
                <TableRow key={gr.id}>
                  <TableCell className="font-mono">{gr.number}</TableCell>
                  <TableCell>{formatDateOnly(new Date(gr.receipt_date))}</TableCell>
                  <TableCell>{formatUser(storekeeper)}</TableCell>
                  <TableCell>
                    <Badge variant="outline">{messages.status[statusKey]}</Badge>
                  </TableCell>
                  <TableCell className="text-right">
                    <Button asChild type="button" size="sm" variant="ghost">
                      <Link
                        {...({
                          to: '/goods-receipts/$goodsReceiptId',
                          params: { goodsReceiptId: String(gr.id) },
                        } as unknown as React.ComponentProps<typeof Link>)}
                        data-testid={`gr-open-${gr.id}`}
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
