import type { ReactNode } from 'react'

import { Label } from '@/components/ui/label'
import { cn } from '@/lib/utils'

interface FormFieldProps {
  label: string
  htmlFor: string
  /** Validation error message (already-resolved). `undefined` hides the row. */
  error?: string
  required?: boolean
  /** Optional small hint shown below the label. */
  hint?: string
  children: ReactNode
}

/**
 * Compact label + control + error + (optional) hint stack used by every
 * nomenclature form. Spacing matches the inspector's dense MES typography
 * (level 5). The required-marker is a CSS pseudo-element so screen readers
 * still announce the field name cleanly — `aria-required` on the control
 * is what ATs actually pick up.
 */
export function FormField({ label, htmlFor, error, required, hint, children }: FormFieldProps) {
  return (
    <div className="space-y-1.5">
      <Label
        htmlFor={htmlFor}
        className={cn(required && 'after:ml-0.5 after:text-destructive after:content-["*"]')}
      >
        {label}
      </Label>
      {children}
      {hint ? <p className="text-xs text-muted-foreground">{hint}</p> : null}
      {error ? (
        <p className="text-xs text-destructive" role="alert">
          {error}
        </p>
      ) : null}
    </div>
  )
}
