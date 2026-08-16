import { cn } from '@/lib/utils'
import type { ReactNode } from 'react'

interface DocFieldProps {
  label: string
  children: ReactNode
  span?: 1 | 2 | 3 | 4
  required?: boolean
  hint?: string
  error?: string
  className?: string
}

const SPAN_CLASS: Record<NonNullable<DocFieldProps['span']>, string> = {
  1: 'col-span-1',
  2: 'col-span-2',
  3: 'col-span-3',
  4: 'col-span-4',
}

export function DocField({
  label,
  children,
  span = 1,
  required,
  hint,
  error,
  className,
}: DocFieldProps) {
  return (
    <div className={cn('flex min-w-0 flex-col gap-1.5', SPAN_CLASS[span], className)}>
      <div className="inline-flex items-center gap-1 text-[10px] font-semibold uppercase tracking-[0.1em] text-text-secondary">
        {label}
        {required && <span className="text-accent">*</span>}
      </div>
      {children}
      {hint && !error && <span className="text-[10.5px] text-text-muted">{hint}</span>}
      {error && <span className="text-[10.5px] font-medium text-destructive">{error}</span>}
    </div>
  )
}
