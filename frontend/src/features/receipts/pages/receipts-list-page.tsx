import { PageHeader } from '@/components/layout/page-header'
import { Button } from '@/components/ui/button'
import { receiptsListQuery } from '@/features/receipts/queries/receipts-list-query'
import { messages } from '@/lib/i18n/messages'
import { Route } from '@/routes/projects/$projectId/_layout/receipts/index'
import { useSuspenseQuery } from '@tanstack/react-query'
import { useNavigate } from '@tanstack/react-router'
import { Plus } from 'lucide-react'
import { useState } from 'react'
import { ReceiptCreateDialog } from '../components/receipt-create-dialog'
import { ReceiptsListTable } from '../components/receipts-list-table'

/**
 * Receipts list page (T3.10).
 *
 * Reuses `receiptsListQuery` from the inventory feature (created in W3-B3),
 * because the same query backs both the embedded preview inside the
 * Inventory tab and the dedicated list. Single source of truth, single
 * cache key.
 *
 * "+ Прихід" header action opens a Dialog that creates a draft receipt and
 * navigates to its detail page so the user can immediately add lines.
 */
export function ReceiptsListPage() {
  const { projectId } = Route.useParams()
  const { data: receipts } = useSuspenseQuery(receiptsListQuery(projectId))
  const [createOpen, setCreateOpen] = useState(false)
  const navigate = useNavigate()

  return (
    <>
      <PageHeader
        title={messages.nav.receipts}
        subtitle={messages.receipts.subtitle}
        actions={
          <Button type="button" onClick={() => setCreateOpen(true)}>
            <Plus size={14} aria-hidden />
            {messages.receipts.create}
          </Button>
        }
      />
      <ReceiptsListTable receipts={receipts} projectId={projectId} />
      <ReceiptCreateDialog
        open={createOpen}
        onOpenChange={setCreateOpen}
        projectId={projectId}
        onCreated={(receipt) =>
          navigate({
            to: '/projects/$projectId/receipts/$stockReceiptId/',
            params: { projectId, stockReceiptId: receipt.id },
          })
        }
      />
    </>
  )
}
