import { Button } from '@/components/ui/button'
import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { Check, Printer, Save, Trash2, Undo2 } from 'lucide-react'
import { type ReactNode, useState } from 'react'
import { type DocStatus, DocStatusBadge } from './doc-status-badge'

export interface DocHistoryItem {
  /** Display timestamp (already formatted, e.g. "13.05.2026 11:14"). */
  t: string
  /** Actor identifier (e.g. tab_no, login). */
  actor: string
  /** Verb describing what happened. */
  label: string
  /** Bullet color — CSS color expression, with optional glow shadow already applied via `dotGlow`. */
  dotColor?: string
  /** Optional box-shadow value applied to the dot. */
  dotGlow?: string
}

export interface DocStatusRailProps {
  status: DocStatus
  docNumber: string
  /** True while a save-draft mutation is pending; renders the "Не збережено" pill. */
  unsaved?: boolean
  /** Disables the post button when business validation hasn't passed. */
  canPost?: boolean
  onSaveDraft?: () => void
  onPost?: () => void
  onUnpost?: () => void
  onDelete?: () => void
  /** Reverse-chronological list of events (newest first). */
  history?: DocHistoryItem[]
  /** Label for the print button (e.g. "Друк НВ"). */
  printLabel?: string
  onPrint?: () => void
  /** Per-action pending indicators forwarded from the parent's mutations. */
  isPending?: {
    saveDraft?: boolean
    post?: boolean
    unpost?: boolean
    delete?: boolean
  }
  /** Опційні картки під STATUS — для doc-specific actions (наприклад
   *  «Прихідний ордер на товар» на PR editor). */
  extraCards?: ReactNode
}

const railCard = 'rounded-md border border-border bg-bg-card p-3.5'
const railLabel = 'mb-2.5 text-[10px] font-semibold uppercase tracking-[0.1em] text-text-secondary'

/**
 * Right-rail companion for every document editor (MIN / GR / PR / SR).
 *
 * Hosts the status pill, state-transition buttons (status-aware), history
 * timeline, and quick tools (Print).
 *
 * Status branches per AGENTS.md rule 11 — documents have only DRAFT|POSTED
 * lifecycle; no terminal CANCELLED. The "cancel" semantic for posted docs
 * is `unpost`; for drafts it's `delete`.
 *
 * Visual reference: `MES Design System/ui_kits/mes-app/components/DocCommon.jsx`
 * (DocStatusRail at line 89).
 */
export function DocStatusRail({
  status,
  docNumber,
  unsaved = false,
  canPost = true,
  onSaveDraft,
  onPost,
  onUnpost,
  onDelete,
  history,
  printLabel = messages.documents.common.print,
  onPrint,
  isPending,
  extraCards,
}: DocStatusRailProps) {
  const [unpostOpen, setUnpostOpen] = useState(false)
  const [deleteOpen, setDeleteOpen] = useState(false)

  return (
    <aside
      className="sticky top-3 flex w-[280px] flex-col gap-3 self-start"
      data-slot="doc-status-rail"
      data-status={status}
    >
      {/* STATUS card */}
      <div className={railCard}>
        <div className={railLabel}>{messages.documents.common.statusLabel}</div>
        <div className="mb-3.5 flex items-center justify-between gap-2">
          <DocStatusBadge status={status} />
          {unsaved && (
            <span className="inline-flex items-center gap-1.5 rounded-full border border-status-issued/30 bg-status-issued-bg px-1.5 py-[2px] text-[10px] font-semibold tracking-[0.04em] text-status-issued">
              <span
                className="size-1.5 rounded-full bg-status-issued"
                style={{ boxShadow: '0 0 6px var(--color-warning)' }}
                aria-hidden
              />
              {messages.documents.common.unsaved}
            </span>
          )}
        </div>

        <div className="flex flex-col gap-1.5">
          {status === 'draft' && (
            <>
              <Button
                type="button"
                disabled={!canPost || isPending?.post}
                onClick={onPost}
                data-slot="post-btn"
              >
                <Check aria-hidden className="size-3.5" />
                {messages.documents.common.saveAndPost}
              </Button>
              <Button
                type="button"
                variant="secondary"
                disabled={isPending?.saveDraft}
                onClick={onSaveDraft}
                data-slot="save-draft-btn"
              >
                <Save aria-hidden className="size-3.5" />
                {messages.documents.common.saveDraft}
              </Button>
              <Button
                type="button"
                variant="ghost"
                disabled={isPending?.delete}
                onClick={() => setDeleteOpen(true)}
                data-slot="delete-btn"
              >
                <Trash2 aria-hidden className="size-3.5" />
                {messages.common.delete}
              </Button>
            </>
          )}
          {status === 'posted' && (
            <Button
              type="button"
              variant="secondary"
              disabled={isPending?.unpost}
              onClick={() => setUnpostOpen(true)}
              data-slot="unpost-btn"
            >
              <Undo2 aria-hidden className="size-3.5" />
              {messages.documents.common.unpost}
            </Button>
          )}
        </div>
      </div>

      {extraCards}

      {/* HISTORY card */}
      {history && history.length > 0 && (
        <div className={railCard}>
          <div className={railLabel}>{messages.documents.common.history}</div>
          <DocHistoryTimeline items={history} />
        </div>
      )}

      {/* TOOLS card */}
      <div className={railCard}>
        <div className={railLabel}>{messages.common.actions}</div>
        <div className="flex flex-col gap-1">
          <Button type="button" variant="secondary" onClick={onPrint} data-slot="print-btn">
            <Printer aria-hidden className="size-3.5" />
            {printLabel}
          </Button>
        </div>
      </div>

      <ConfirmDialog
        open={unpostOpen}
        onOpenChange={setUnpostOpen}
        title={messages.documents.common.confirmUnpost.title(docNumber)}
        description={messages.documents.common.confirmUnpost.body}
        confirmLabel={messages.documents.common.unpost}
        variant="destructive"
        isPending={isPending?.unpost}
        onConfirm={() => {
          onUnpost?.()
          setUnpostOpen(false)
        }}
      />
      <ConfirmDialog
        open={deleteOpen}
        onOpenChange={setDeleteOpen}
        title={messages.documents.common.confirmDelete.title(docNumber)}
        description={messages.documents.common.confirmDelete.body}
        confirmLabel={messages.common.delete}
        variant="destructive"
        isPending={isPending?.delete}
        onConfirm={() => {
          onDelete?.()
          setDeleteOpen(false)
        }}
      />
    </aside>
  )
}

function DocHistoryTimeline({ items }: { items: readonly DocHistoryItem[] }) {
  return (
    <div className="flex flex-col gap-2.5">
      {items.map((it, i) => (
        <div key={`${it.t}-${i}`} className="flex gap-2.5">
          <span
            className={cn(
              'mt-[5px] size-2 shrink-0 rounded-full',
              it.dotColor ? '' : 'bg-text-muted',
            )}
            style={
              it.dotColor ? { background: it.dotColor, boxShadow: it.dotGlow ?? 'none' } : undefined
            }
            aria-hidden
          />
          <div className="flex min-w-0 flex-1 flex-col gap-0.5">
            <div className="text-xs font-medium text-text-primary">{it.label}</div>
            <div className="font-mono text-[10.5px] text-text-muted">
              {it.t} · {it.actor}
            </div>
          </div>
        </div>
      ))}
    </div>
  )
}
