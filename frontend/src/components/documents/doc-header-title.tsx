import { cn } from '@/lib/utils'
import { type DocStatus, DocStatusBadge } from './doc-status-badge'

export interface SublineItem {
  label: string
  value: string
  /** Render value in JetBrains Mono with tabular-nums (default true for numbers/IDs/dates). */
  mono?: boolean
}

interface DocHeaderTitleProps {
  /** Document number (e.g. "НВ-K01"). Rendered mono lime, 24px. */
  id: string
  status: DocStatus
  /** Compact pill before the title (e.g. "MIN · ВИДАЧА В ЦЕХ"). */
  codeBadge?: string
  subline?: SublineItem[]
  className?: string
}

/**
 * Document detail-page header. Mirrors the mockup `DocHeaderTitle`
 * (`MES Design System/ui_kits/mes-app/components/DocCommon.jsx:28`).
 *
 * - Mono-lime ID at 24px / weight 700 / tracking-tight.
 * - DocStatusBadge inline beside the ID.
 * - Optional uppercase code badge before the ID (e.g. "MIN · ВИДАЧА В ЦЕХ").
 * - Subline of label/value pairs at 11px below.
 */
export function DocHeaderTitle({ id, status, codeBadge, subline, className }: DocHeaderTitleProps) {
  return (
    <div className={cn('flex flex-col gap-2', className)} data-slot="doc-header-title">
      <div className="flex flex-wrap items-center gap-3">
        {codeBadge && (
          <span className="rounded border border-border bg-bg-card px-2 py-[2px] font-mono text-[10px] font-semibold uppercase tracking-[0.06em] text-text-secondary">
            {codeBadge}
          </span>
        )}
        <h1
          className="m-0 font-mono text-[24px] font-bold leading-tight tracking-tight tabular-nums text-accent"
          data-slot="doc-number"
        >
          {id}
        </h1>
        <DocStatusBadge status={status} />
      </div>
      {subline && subline.length > 0 && (
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-[11px] text-text-muted">
          {subline.map((s, i) => (
            <span key={`${s.label}-${i}`}>
              {s.label}:{' '}
              <strong
                className={cn('font-medium text-text-primary', s.mono && 'font-mono tabular-nums')}
              >
                {s.value}
              </strong>
            </span>
          ))}
        </div>
      )}
    </div>
  )
}
