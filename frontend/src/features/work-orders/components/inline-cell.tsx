import { cn } from '@/lib/utils'
/**
 * Reusable inline-edit primitive for table cells.
 *
 * Behaviour (spec §4.3):
 *  - shows the formatted value as a "ghost-input" — looks like text until
 *    focused, then reveals an editable control with a focus ring;
 *  - commits on `blur` (and on `Enter`); reverts on `Escape`;
 *  - parses the raw text via `parse`. `null` from `parse` means "invalid"
 *    — the input reverts to the optimistic value and `onSave` is NOT
 *    called;
 *  - wraps `onSave` in `startTransition` and uses React 19's
 *    `useOptimistic` so the cell never visibly snaps back during the
 *    network round-trip;
 *  - on save error, restores the original `value` and resets the draft
 *    text. The caller's mutation hook owns user-facing toasts.
 *
 * Usage notes for downstream consumers (W4-B13 detail pages):
 *  - This primitive carries a single `T` value. The `*Actual` mutation
 *    hooks (`use-update-issue-line-actual`, etc.) ALSO require a
 *    non-empty `reason` field — wrap the cell in a parent component
 *    that prompts for the reason and supplies it inside `onSave`.
 *    Don't pipe a number directly to `mutateAsync`.
 *  - `disabled` blocks all editing. Use `canEditPlannedQty` /
 *    `canEditActualQty` from `utils/can-edit-line.ts` to drive it.
 *  - The component is a client interactive primitive. Don't import it
 *    from a Server Component.
 */
import type { FocusEvent, KeyboardEvent } from 'react'
import { useOptimistic, useRef, useState, useTransition } from 'react'

interface InlineCellProps<T> {
  /** The current persisted value (server source of truth). */
  value: T
  /** Persists `next` to the backend. Resolves on success, throws on error. */
  onSave: (next: T) => Promise<unknown>
  /** Renders a `T` as the user-visible string. */
  format: (value: T) => string
  /** Parses raw input text. Return `null` to reject the edit. */
  parse: (raw: string) => T | null
  disabled?: boolean
  className?: string
  inputMode?: 'numeric' | 'decimal' | 'text'
  align?: 'left' | 'right'
  /**
   * Visual variant.
   *  - `'ghost'` (default) — borderless until focused. Used inside data
   *    tables where every row already wears its own border.
   *  - `'bordered'` — looks like a regular form input (border + bg) at
   *    rest. Used in header cards where ghost-inputs read as static text
   *    and confuse the user about editability.
   */
  variant?: 'ghost' | 'bordered'
  'aria-label'?: string
}

export function InlineCell<T>({
  value,
  onSave,
  format,
  parse,
  disabled,
  className,
  inputMode = 'text',
  align = 'left',
  variant = 'ghost',
  'aria-label': ariaLabel,
}: InlineCellProps<T>) {
  // useOptimistic gives us a "what the cell *should* show right now" channel
  // that React auto-resets when the surrounding transition settles.
  const [optimistic, setOptimistic] = useOptimistic(value)
  const [, startTransition] = useTransition()
  // `draft` is the literal text in the input. We seed it from format(value)
  // and resync on blur/cancel; we intentionally don't re-seed on every
  // parent re-render — that would clobber an in-flight edit. If the parent
  // pushes a new `value` while the cell is unfocused, the next focus/blur
  // round-trip will re-align via the `format(value)` reset paths below.
  const [draft, setDraft] = useState<string>(() => format(value))
  // Escape sets this to true so the upcoming blur skips commit.
  // setDraft from inside the keydown handler is async (React state) — the
  // blur handler runs synchronously right after and would otherwise read
  // the stale `123` text and try to save it. Ref bypasses that timing gap.
  const cancelNextBlurRef = useRef(false)

  const commit = () => {
    if (disabled) return
    const next = parse(draft)
    if (next === null) {
      // invalid → revert to whatever the cell currently displays
      setDraft(format(optimistic))
      return
    }
    if (Object.is(next, optimistic)) return // no-op (avoid pointless POST)
    startTransition(async () => {
      setOptimistic(next)
      try {
        await onSave(next)
      } catch {
        // Caller surfaces the toast; we just reset the visible draft so the
        // cell text agrees with the persisted state again.
        setDraft(format(value))
      }
    })
  }

  const handleKeyDown = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === 'Enter') {
      e.preventDefault()
      e.currentTarget.blur()
    } else if (e.key === 'Escape') {
      e.preventDefault()
      cancelNextBlurRef.current = true
      setDraft(format(value))
      e.currentTarget.blur()
    }
  }

  const handleBlur = (_e: FocusEvent<HTMLInputElement>) => {
    if (cancelNextBlurRef.current) {
      cancelNextBlurRef.current = false
      return
    }
    commit()
  }

  return (
    <input
      type="text"
      value={draft}
      onChange={(e) => setDraft(e.target.value)}
      onBlur={handleBlur}
      onKeyDown={handleKeyDown}
      disabled={disabled}
      inputMode={inputMode}
      aria-label={ariaLabel}
      data-slot="inline-cell"
      data-disabled={disabled ? 'true' : undefined}
      className={cn(
        'w-full rounded font-mono tabular-nums outline-none transition-colors',
        variant === 'ghost'
          ? 'bg-transparent px-2 py-1 focus:bg-secondary focus:ring-1 focus:ring-primary'
          : 'border border-input bg-background px-2.5 py-1.5 text-sm shadow-xs focus:border-ring focus:ring-2 focus:ring-ring/40',
        align === 'right' ? 'text-right' : 'text-left',
        disabled &&
          (variant === 'ghost'
            ? 'cursor-not-allowed text-muted-foreground'
            : 'cursor-not-allowed border-dashed bg-muted/40 text-muted-foreground'),
        className,
      )}
    />
  )
}
