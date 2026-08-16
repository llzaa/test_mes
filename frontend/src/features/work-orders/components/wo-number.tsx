import { formatWoNumber } from '@/lib/format'
import { cn } from '@/lib/utils'

interface WoNumberProps {
  id: string | number
  /** Year used in the formatted prefix; defaults to 2026 (current MES year). */
  year?: number
  size?: 'sm' | 'md' | 'lg' | 'xl' | '2xl'
  className?: string
}

const SIZE_CLASS = {
  sm: 'text-xs',
  md: 'text-sm',
  lg: 'text-base',
  xl: 'text-xl',
  '2xl': 'text-2xl',
} as const

/**
 * Inline display of a WO number in MES canonical format (`C-2026-0241`).
 *
 * Mirrors `MES Design System-handoff/ui_kits/mes-app/components/Primitives.jsx`'s
 * `WoNumber`: monospaced + tabular numbers + lime accent.
 */
export function WoNumber({ id, year, size = 'md', className }: WoNumberProps) {
  return (
    <span
      data-slot="wo-number"
      className={cn(
        'font-mono font-semibold tabular-nums tracking-tight text-accent',
        SIZE_CLASS[size],
        className,
      )}
    >
      {formatWoNumber(id, year)}
    </span>
  )
}
