import { type VariantProps, cva } from 'class-variance-authority'
import type { ReactNode } from 'react'

import { cn } from '@/lib/utils'

/**
 * Generic status pill — small mono-uppercase chip with the MES
 * fg/bg/glow token triplet.
 *
 * Reference: `MES Design System-handoff/ui_kits/mes-app/screens/ProjectsList.jsx`
 * StatusPill (10px mono, weight 600, 0.08em tracking, 2×8 padding,
 * border-radius 999px, optional lime/amber/red glow).
 *
 * Used for inherently-categorical states (project active/archived,
 * receipt confirmed/draft, cutter run completed/pending). Work-order
 * status keeps its dedicated `WoStatusBadge` because it carries a
 * leading dot + enum-locked tone mapping; projects/receipts pick a
 * tone semantically.
 */
const pillVariants = cva(
  // `inline-block` (not flex) lets the natural line-height control the
  // visible height; an inline-flex container collapses to font-size,
  // clipping Cyrillic ascenders/descenders past the rounded border.
  // Handoff matches at 1.5 leading on a 10 px font → 19 px box.
  'inline-block rounded-full border font-mono font-semibold uppercase tracking-[0.08em] text-[10px] leading-[1.5] px-2 py-0.5 whitespace-nowrap',
  {
    variants: {
      tone: {
        accent:
          'bg-status-posted-bg text-status-posted border-status-posted/30 [box-shadow:var(--status-posted-glow)]',
        warning:
          'bg-status-issued-bg text-status-issued border-status-issued/30 [box-shadow:var(--status-issued-glow)]',
        danger:
          'bg-status-cancelled-bg text-status-cancelled border-status-cancelled/30 [box-shadow:var(--status-cancelled-glow)]',
        neutral: 'bg-secondary text-muted-foreground border-border',
        muted: 'bg-bg-card text-text-muted border-border-light',
      },
    },
    defaultVariants: {
      tone: 'neutral',
    },
  },
)

export interface StatusPillProps extends VariantProps<typeof pillVariants> {
  children: ReactNode
  className?: string
}

export function StatusPill({ tone, children, className }: StatusPillProps) {
  return <span className={cn(pillVariants({ tone }), className)}>{children}</span>
}
