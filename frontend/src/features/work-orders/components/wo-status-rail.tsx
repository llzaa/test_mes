import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { WoDeleteDialog } from '@/features/work-orders/components/wo-delete-dialog'
import { WoPostDialog } from '@/features/work-orders/components/wo-post-dialog'
import { WoStatusBadge } from '@/features/work-orders/components/wo-status-badge'
import { useUnpostWorkOrder } from '@/features/work-orders/hooks/use-unpost-wo'
import type { WoStatus } from '@/features/work-orders/types'
import { canDelete, canPost, canUnpost } from '@/features/work-orders/utils/can-transition'
import type { WorkOrderOut } from '@/lib/api/generated/types.ts/workOrderOut'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { CheckCircle2, RotateCcw, Trash2 } from 'lucide-react'
import { useEffect, useState } from 'react'

/**
 * Right-rail companion for the WO detail page (ADR-0004 — two-state).
 *
 * Hosts the status badge і три lifecycle-дії (Провести / Розпровести /
 * Видалити). Sticky на desktop; перетворюється на звичайну картку у потоці
 * на вузьких viewport-ах.
 *
 * Keyboard parity: Cmd/Ctrl+Enter triggers the primary transition for the
 * current state (post for draft, unpost for posted). The `e` shortcut for
 * focusing inline-cell inputs живе на header-card, де знаходяться поля.
 */
interface WoStatusRailProps {
  wo: WorkOrderOut
}

export function WoStatusRail({ wo }: WoStatusRailProps) {
  const status = wo.status as WoStatus

  const unpostMutation = useUnpostWorkOrder(wo.id)

  const [postOpen, setPostOpen] = useState(false)
  const [unpostOpen, setUnpostOpen] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)

  // Cmd/Ctrl+Enter → fire the primary transition for the current state.
  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      const target = e.target as HTMLElement
      if (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable) {
        return
      }
      if (e.key === 'Enter' && (e.metaKey || e.ctrlKey)) {
        if (canPost(status)) {
          e.preventDefault()
          setPostOpen(true)
        } else if (canUnpost(status)) {
          e.preventDefault()
          setUnpostOpen(true)
        }
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [status])

  const onConfirmUnpost = async () => {
    try {
      await unpostMutation.mutateAsync({ workOrderId: wo.id, data: {} })
      setUnpostOpen(false)
    } catch {
      // Toast covers it; keep the dialog open for retry.
    }
  }

  return (
    <aside
      data-slot="wo-status-rail"
      className="flex flex-col gap-3 lg:sticky lg:top-3 lg:self-start"
    >
      <RailCard label={messages.workOrders.rail.status}>
        <div className="mb-3 flex items-center">
          <WoStatusBadge status={wo.status} />
        </div>
        <div className="flex flex-col gap-1.5">
          {canPost(status) && (
            <Button
              type="button"
              size="sm"
              data-testid="wo-action-post"
              onClick={() => setPostOpen(true)}
            >
              <CheckCircle2 className="size-3.5" aria-hidden /> {messages.workOrders.actions.post}
            </Button>
          )}
          {canUnpost(status) && (
            <Button
              type="button"
              size="sm"
              variant="secondary"
              data-testid="wo-action-unpost"
              onClick={() => setUnpostOpen(true)}
              disabled={unpostMutation.isPending}
            >
              <RotateCcw className="size-3.5" aria-hidden /> {messages.workOrders.actions.unpost}
            </Button>
          )}
          {canDelete(status) && (
            <Button
              type="button"
              size="sm"
              variant="ghost"
              data-testid="wo-action-delete"
              onClick={() => setDeleteOpen(true)}
            >
              <Trash2 className="size-3.5" aria-hidden /> {messages.workOrders.actions.delete}
            </Button>
          )}
          {status === 'posted' && (
            <p className="text-xs italic text-muted-foreground">
              {messages.workOrders.rail.postedHint}
            </p>
          )}
        </div>
      </RailCard>

      <WoPostDialog open={postOpen} onOpenChange={setPostOpen} workOrderId={wo.id} />
      <ConfirmDialog
        open={unpostOpen}
        onOpenChange={setUnpostOpen}
        title={messages.workOrders.confirmUnpost.title}
        description={messages.workOrders.confirmUnpost.description}
        confirmLabel={messages.workOrders.confirmUnpost.confirm}
        variant="info"
        isPending={unpostMutation.isPending}
        onConfirm={onConfirmUnpost}
      />
      <WoDeleteDialog
        open={deleteOpen}
        onOpenChange={setDeleteOpen}
        workOrderId={wo.id}
        projectId={wo.project_id}
      />
    </aside>
  )
}

function RailCard({
  label,
  children,
  className,
}: {
  label: string
  children: React.ReactNode
  className?: string
}) {
  return (
    <div className={cn('rounded-md border border-border bg-card p-3', className)}>
      <div className="mb-2 text-2xs font-medium uppercase tracking-[0.04em] text-muted-foreground">
        {label}
      </div>
      {children}
    </div>
  )
}
