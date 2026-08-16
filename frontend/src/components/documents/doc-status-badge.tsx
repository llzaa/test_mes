import { cn } from '@/lib/utils'

export type DocStatus = 'draft' | 'posted'

const CONFIG: Record<DocStatus, { label: string; fg: string; dotBg: string; dotGlow?: string }> = {
  draft: {
    label: 'чернетка',
    fg: 'text-status-draft',
    dotBg: 'bg-text-muted',
  },
  posted: {
    label: 'проведено',
    fg: 'text-status-posted',
    dotBg: 'bg-status-posted',
    dotGlow: '[box-shadow:var(--status-posted-glow)]',
  },
}

interface DocStatusBadgeProps {
  status: DocStatus
  className?: string
}

export function DocStatusBadge({ status, className }: DocStatusBadgeProps) {
  const c = CONFIG[status]
  return (
    <span
      className={cn(
        'inline-flex items-center gap-[7px] whitespace-nowrap font-sans text-xs font-medium leading-[1.4]',
        c.fg,
        className,
      )}
    >
      <span className={cn('inline-block size-[7px] shrink-0 rounded-full', c.dotBg, c.dotGlow)} />
      {c.label}
    </span>
  )
}
