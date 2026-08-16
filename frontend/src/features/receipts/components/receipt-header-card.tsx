import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { ReceiptStatusBadge } from '@/features/receipts/components/receipts-list-table'
import { usePostReceipt } from '@/features/receipts/hooks/use-post-receipt'
import { useUnpostReceipt } from '@/features/receipts/hooks/use-unpost-receipt'
import { useUpdateReceipt } from '@/features/receipts/hooks/use-update-receipt'
import { InlineCell } from '@/features/work-orders/components/inline-cell'
import type { StockReceiptOut } from '@/lib/api/generated/types.ts/stockReceiptOut'
import type { StockReceiptUpdate } from '@/lib/api/generated/types.ts/stockReceiptUpdate'
import { formatDate } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { type ReactNode, useState } from 'react'

/**
 * Receipt detail header card.
 *
 * Universal post/unpost (no CANCELLED status):
 *   - `draft`  — inline-editable; "Провести" enabled.
 *   - `posted` — read-only; "Розпровести" enabled (soft-deletes the lots
 *                this receipt created, returns to DRAFT).
 *
 * Each editable field commits a single-key partial via `useUpdateReceipt`
 * — the backend treats `StockReceiptUpdate` as a partial patch.
 */
interface ReceiptHeaderCardProps {
  receipt: StockReceiptOut
  projectId: number
}

export function ReceiptHeaderCard({ receipt, projectId }: ReceiptHeaderCardProps) {
  const status = receipt.status
  const editable = status === 'draft'
  const update = useUpdateReceipt(receipt.id, projectId)
  const postMutation = usePostReceipt(receipt.id, projectId)
  const unpostMutation = useUnpostReceipt(receipt.id, projectId)

  const [postOpen, setPostOpen] = useState(false)
  const [unpostOpen, setUnpostOpen] = useState(false)

  const commit = async (patch: StockReceiptUpdate) => {
    await update.mutateAsync({ stockReceiptId: receipt.id, data: patch })
  }

  const onConfirmPost = async () => {
    try {
      await postMutation.mutateAsync({ stockReceiptId: receipt.id })
      setPostOpen(false)
    } catch {
      // Toast surfaces the error; keep the dialog open so the user can retry.
    }
  }

  const onConfirmUnpost = async () => {
    try {
      await unpostMutation.mutateAsync({ stockReceiptId: receipt.id })
      setUnpostOpen(false)
    } catch {
      // Toast surfaces the error; keep the dialog open so the user can retry.
    }
  }

  const canPost = status === 'draft'
  const canUnpost = status === 'posted'

  return (
    <section
      data-slot="receipt-header-card"
      aria-label={messages.receipts.detail.sectionLabel}
      className="rounded-md border border-border bg-card"
    >
      {/* Top strip: identity + actions ----------------------------------- */}
      <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border px-4 py-3">
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="font-mono text-lg font-semibold tracking-tight" data-testid="receipt-id">
            R-{receipt.id.toString().padStart(4, '0')}
          </h2>
          <ReceiptStatusBadge status={receipt.status} />
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            size="sm"
            data-testid="receipt-action-post"
            onClick={() => setPostOpen(true)}
            disabled={!canPost || postMutation.isPending}
          >
            {messages.receipts.detail.actions.post}
          </Button>
          <Button
            type="button"
            size="sm"
            variant="ghost"
            data-testid="receipt-action-unpost"
            onClick={() => setUnpostOpen(true)}
            disabled={!canUnpost || unpostMutation.isPending}
          >
            {messages.receipts.detail.actions.unpost}
          </Button>
        </div>
      </div>

      {/* State-transition confirms --------------------------------------- */}
      <ConfirmDialog
        open={postOpen}
        onOpenChange={setPostOpen}
        title={messages.receipts.confirmPost.title}
        description={messages.receipts.confirmPost.description}
        confirmLabel={messages.receipts.confirmPost.confirm}
        variant="info"
        isPending={postMutation.isPending}
        onConfirm={onConfirmPost}
      />
      <ConfirmDialog
        open={unpostOpen}
        onOpenChange={setUnpostOpen}
        title={messages.receipts.confirmUnpost.title}
        description={messages.receipts.confirmUnpost.description}
        confirmLabel={messages.receipts.confirmUnpost.confirm}
        variant="destructive"
        isPending={unpostMutation.isPending}
        onConfirm={onConfirmUnpost}
      />

      {/* Read-only timestamp strip --------------------------------------- */}
      <dl className="grid grid-cols-2 gap-x-6 gap-y-2 border-b border-border px-4 py-3 sm:grid-cols-3">
        <Stat label={messages.receipts.detail.fields.createdAt}>
          {formatTs(receipt.created_at)}
        </Stat>
        <Stat label={messages.receipts.detail.fields.postedAt}>{formatTs(receipt.posted_at)}</Stat>
      </dl>

      {/* Editable body --------------------------------------------------- */}
      <div className={cn('grid grid-cols-1 gap-x-6 gap-y-3 px-4 py-4 sm:grid-cols-2')}>
        <Field label={messages.receipts.detail.fields.title}>
          <InlineText
            value={receipt.title}
            disabled={!editable}
            ariaLabel={messages.receipts.detail.fields.title}
            onSave={(v) => commit({ title: v })}
          />
        </Field>
        <Field label={messages.receipts.detail.fields.documentNumber}>
          <InlineText
            value={receipt.document_number}
            disabled={!editable}
            ariaLabel={messages.receipts.detail.fields.documentNumber}
            onSave={(v) => commit({ document_number: v })}
          />
        </Field>
        <Field className="sm:col-span-2" label={messages.receipts.detail.fields.notes}>
          <InlineText
            value={receipt.notes}
            disabled={!editable}
            ariaLabel={messages.receipts.detail.fields.notes}
            onSave={(v) => commit({ notes: v })}
          />
        </Field>
      </div>
    </section>
  )
}

// --- Internal helpers ------------------------------------------------------

function Field({
  label,
  children,
  className,
}: {
  label: string
  children: ReactNode
  className?: string
}) {
  return (
    <div className={cn('flex flex-col gap-1 text-xs', className)}>
      <span className="font-medium text-muted-foreground">{label}</span>
      <span className="text-sm text-foreground">{children}</span>
    </div>
  )
}

function Stat({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="font-mono text-muted-foreground">{label}</dt>
      <dd className="font-mono text-xs tabular-nums text-foreground">{children}</dd>
    </div>
  )
}

function formatTs(ts: string | null): string {
  if (!ts) return '—'
  const d = new Date(ts)
  return Number.isNaN(d.getTime()) ? '—' : formatDate(d)
}

interface InlineTextProps {
  value: string
  disabled: boolean
  ariaLabel: string
  onSave: (next: string) => Promise<unknown>
}

function InlineText({ value, disabled, ariaLabel, onSave }: InlineTextProps) {
  return (
    <InlineCell<string>
      value={value}
      disabled={disabled}
      aria-label={ariaLabel}
      variant="bordered"
      format={(v) => v}
      parse={(raw) => raw}
      onSave={onSave}
    />
  )
}
