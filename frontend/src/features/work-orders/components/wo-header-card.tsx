import { InlineCell } from '@/features/work-orders/components/inline-cell'
import { WoDetailSection } from '@/features/work-orders/components/wo-detail-section'
import { useUpdateWorkOrder } from '@/features/work-orders/hooks/use-update-work-order'
import type { WoStatus } from '@/features/work-orders/types'
import { canEditNotes } from '@/features/work-orders/utils/can-edit-line'
import type { WorkOrderOut } from '@/lib/api/generated/types.ts/workOrderOut'
import type { WorkOrderUpdate } from '@/lib/api/generated/types.ts/workOrderUpdate'
import { formatDate } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'
import { FileText } from 'lucide-react'
import { type ReactNode, useEffect, useRef } from 'react'

/**
 * Header card on the WO detail page — identity timestamps + inline-editable
 * field grid. Action buttons (Post/Unpost/Delete) live in
 * `<WoStatusRail>` now; this component stays focused on the header data.
 *
 * Each editable field commits on blur via `useUpdateWorkOrder` — backend
 * treats `WorkOrderUpdate` as a partial patch (every key optional + nullable),
 * so we send single-key payloads. Decimals flow as strings end-to-end
 * (uk-locale parse → `String(n)` payload).
 *
 * Keyboard shortcut: `e` focuses the first non-disabled inline input
 * (typing inside an input/textarea suppresses the shortcut).
 *
 * Section is collapsible — defaults to expanded for `draft` (where the
 * fields are actually editable) and collapsed for everything else, since
 * read-only metadata is already summarised in the timestamp strip.
 */
interface WoHeaderCardProps {
  wo: WorkOrderOut
}

export function WoHeaderCard({ wo }: WoHeaderCardProps) {
  const status = wo.status as WoStatus
  const editable = canEditNotes(status)
  const update = useUpdateWorkOrder(wo.id)

  const sectionRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    function handleKeyDown(e: KeyboardEvent) {
      const target = e.target as HTMLElement
      if (target.tagName === 'INPUT' || target.tagName === 'TEXTAREA' || target.isContentEditable) {
        return
      }
      if (e.key === 'e' && !e.metaKey && !e.ctrlKey && !e.altKey) {
        const firstInput = sectionRef.current?.querySelector<HTMLInputElement>(
          'input[data-slot="inline-cell"]:not([disabled])',
        )
        if (firstInput) {
          e.preventDefault()
          firstInput.focus()
        }
      }
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [])

  const commit = async (patch: WorkOrderUpdate) => {
    await update.mutateAsync({ workOrderId: wo.id, data: patch })
  }

  return (
    <WoDetailSection
      title={messages.workOrders.sections.header}
      hint={editable ? 'Заповніть, щоб провести наряд' : 'тільки перегляд — наряд проведено'}
      icon={<FileText className="size-3.5" aria-hidden />}
      collapsible
    >
      <div ref={sectionRef} data-testid="wo-header-card">
        {/* Read-only timestamp strip --------------------------------------- */}
        <dl className="grid grid-cols-2 gap-x-6 gap-y-2 border-b border-border px-4 py-3 sm:grid-cols-2">
          <Stat label={messages.workOrders.detail.createdAt}>{formatTs(wo.created_at)}</Stat>
          <Stat label={messages.workOrders.detail.postedAt}>{formatTs(wo.posted_at)}</Stat>
        </dl>

        {/* Editable body — single row of 3 fields with 2 / 4 / 6 grid weights
            (date narrowest → notes widest). On narrow viewports (< sm) the
            grid drops to a single column so each field gets full width. */}
        <div className="grid grid-cols-1 gap-x-4 gap-y-3 px-4 py-4 sm:grid-cols-12">
          <Field className="sm:col-span-2" label={messages.workOrders.fields.workDate}>
            <InlineDate
              value={wo.work_date}
              disabled={!editable}
              ariaLabel={messages.workOrders.fields.workDate}
              onSave={(v) => commit({ work_date: v })}
            />
          </Field>
          <Field className="sm:col-span-10" label={messages.workOrders.fields.notes}>
            <InlineText
              value={wo.notes}
              disabled={!editable}
              ariaLabel={messages.workOrders.fields.notes}
              onSave={(v) => commit({ notes: v })}
            />
          </Field>
        </div>
      </div>
    </WoDetailSection>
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
      <span className="font-medium uppercase tracking-wider text-muted-foreground">{label}</span>
      <span className="text-sm text-foreground">{children}</span>
    </div>
  )
}

function Stat({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-col gap-1">
      <dt className="font-mono text-2xs uppercase tracking-[0.04em] text-muted-foreground">
        {label}
      </dt>
      <dd className="font-mono text-xs tabular-nums text-foreground">{children}</dd>
    </div>
  )
}

function formatTs(ts: string | null): string {
  if (!ts) return '—'
  const d = new Date(ts)
  return Number.isNaN(d.getTime()) ? '—' : formatDate(d)
}

interface InlineProps {
  value: string
  disabled: boolean
  ariaLabel: string
  onSave: (next: string) => Promise<unknown>
}

function InlineText({ value, disabled, ariaLabel, onSave }: InlineProps) {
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

function InlineDate({ value, disabled, ariaLabel, onSave }: InlineProps) {
  return (
    <InlineCell<string>
      value={value}
      disabled={disabled}
      aria-label={ariaLabel}
      variant="bordered"
      format={(v) => v}
      parse={(raw) => {
        const trimmed = raw.trim()
        if (trimmed === '') return null
        return trimmed
      }}
      onSave={onSave}
    />
  )
}
