import { cn } from '@/lib/utils'
import type { ReactNode } from 'react'

interface DocFilterBarProps {
  children: ReactNode
  className?: string
}

/**
 * Container for the document-list filter strip. Renders its children in
 * a wrapping row with the canonical mockup gap (var(--sp-4) = 16px) and
 * a 12px bottom margin separating it from the table card.
 */
export function DocFilterBar({ children, className }: DocFilterBarProps) {
  return (
    <div
      data-slot="doc-filter-bar"
      className={cn('mb-3 flex flex-wrap items-center gap-4', className)}
    >
      {children}
    </div>
  )
}
