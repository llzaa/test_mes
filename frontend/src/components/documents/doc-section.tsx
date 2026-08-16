import { cn } from '@/lib/utils'
import { ChevronDown, ChevronRight, type LucideIcon } from 'lucide-react'
import { type ReactNode, useState } from 'react'

interface DocSectionProps {
  title: string
  /** Subtitle / hint below the title. Truncates gracefully. */
  hint?: string
  icon?: LucideIcon
  /** Slot rendered at the right of the header (e.g. "+ Add line" button). */
  right?: ReactNode
  /** When true the section can be collapsed by clicking the header. */
  collapsible?: boolean
  defaultCollapsed?: boolean
  children: ReactNode
  /** Extra classes for the outer card. */
  className?: string
}

/**
 * Section card primitive — header strip + body card, optionally collapsible.
 *
 * Mirrors mockup `WoSection`
 * (`MES Design System/ui_kits/mes-app/components/WoCommon.jsx:23`).
 * Used as the section container for "Шапка" + "Позиції …" parts inside
 * every document editor.
 */
export function DocSection({
  title,
  hint,
  icon: Icon,
  right,
  collapsible = false,
  defaultCollapsed = false,
  children,
  className,
}: DocSectionProps) {
  const [collapsed, setCollapsed] = useState(defaultCollapsed)
  return (
    <section
      className={cn('overflow-hidden rounded-md border border-border bg-bg-card', className)}
      data-slot="doc-section"
    >
      <header
        className={cn(
          'flex items-center justify-between gap-3 px-3.5 py-2.5',
          !collapsed && 'border-b border-border',
        )}
      >
        {collapsible ? (
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            aria-expanded={!collapsed}
            className="flex min-w-0 flex-1 cursor-pointer items-center gap-2 border-0 bg-transparent p-0 text-left"
            data-slot="doc-section-toggle"
          >
            {collapsed ? (
              <ChevronRight aria-hidden className="size-3.5 shrink-0 text-text-muted" />
            ) : (
              <ChevronDown aria-hidden className="size-3.5 shrink-0 text-text-muted" />
            )}
            {Icon && <Icon aria-hidden className="size-3.5 shrink-0 text-text-secondary" />}
            <span className="min-w-0 flex-1">
              <span className="block text-[13px] font-semibold tracking-tight text-text-primary">
                {title}
              </span>
              {hint && (
                <span className="mt-0.5 block truncate text-[11px] text-text-muted">{hint}</span>
              )}
            </span>
          </button>
        ) : (
          <div className="flex min-w-0 flex-1 items-center gap-2">
            {Icon && <Icon aria-hidden className="size-3.5 shrink-0 text-text-secondary" />}
            <div className="min-w-0 flex-1">
              <div className="text-[13px] font-semibold tracking-tight text-text-primary">
                {title}
              </div>
              {hint && <div className="mt-0.5 truncate text-[11px] text-text-muted">{hint}</div>}
            </div>
          </div>
        )}
        {right && <div className="flex items-center gap-1.5">{right}</div>}
      </header>
      {!collapsed && children}
    </section>
  )
}
