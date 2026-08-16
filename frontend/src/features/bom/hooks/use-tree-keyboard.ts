import { useCallback, useState } from 'react'

interface MinimalRow {
  key: string
  kind: 'asm' | 'part' | 'cyclic' | 'material'
  hasChildren: boolean
  isExpanded: boolean
}

export type KeyboardAction =
  | { type: 'focus'; index: number }
  | { type: 'toggle'; index: number }
  | { type: 'select'; index: number }

/**
 * Pure helper translating a keyboard event + tree state to a single action.
 * Exported for unit testing — the hook below is just stateful glue around
 * this function. Returns `null` for unhandled keys, focus-index OOB, and
 * boundary no-ops (ArrowUp at first row, ArrowDown at last, etc.).
 */
export function computeNextKeyboardAction(
  e: { key: string },
  rows: readonly MinimalRow[],
  focusIndex: number,
): KeyboardAction | null {
  const row = rows[focusIndex]
  if (!row) return null
  switch (e.key) {
    case 'ArrowDown':
      return focusIndex < rows.length - 1 ? { type: 'focus', index: focusIndex + 1 } : null
    case 'ArrowUp':
      return focusIndex > 0 ? { type: 'focus', index: focusIndex - 1 } : null
    case 'ArrowRight':
      return row.hasChildren && !row.isExpanded ? { type: 'toggle', index: focusIndex } : null
    case 'ArrowLeft':
      return row.hasChildren && row.isExpanded ? { type: 'toggle', index: focusIndex } : null
    case 'Enter':
    case ' ':
      return { type: 'select', index: focusIndex }
    case 'Home':
      return focusIndex === 0 ? null : { type: 'focus', index: 0 }
    case 'End': {
      const last = rows.length - 1
      return focusIndex === last ? null : { type: 'focus', index: last }
    }
    default:
      return null
  }
}

interface UseTreeKeyboardArgs {
  rows: readonly MinimalRow[]
  onSelect: (key: string) => void
  onToggle: (key: string) => void
}

/**
 * Tracks focusIndex + dispatches keyboard actions. Returns the index and
 * a `handleKeyDown` for the tree container, plus a `setFocusIndex` for
 * mouse-click sync (`onSelect` sets it via the page consumer).
 *
 * The hook does NOT manage `<div tabIndex>` or focus rings — the consumer
 * mounts the hook on the `<div role="tree">` container with `tabIndex={0}`,
 * and applies a focus class on the row matching `focusIndex` so that the
 * visual focus follows the keyboard.
 */
export function useTreeKeyboard({ rows, onSelect, onToggle }: UseTreeKeyboardArgs) {
  const [focusIndex, setFocusIndex] = useState(0)

  const handleKeyDown = useCallback(
    (e: React.KeyboardEvent<HTMLDivElement>) => {
      const action = computeNextKeyboardAction(e, rows, focusIndex)
      if (!action) return
      e.preventDefault()
      const target = rows[action.index]
      if (!target) return
      switch (action.type) {
        case 'focus':
          setFocusIndex(action.index)
          break
        case 'toggle':
          onToggle(target.key)
          break
        case 'select':
          onSelect(target.key)
          break
      }
    },
    [rows, focusIndex, onSelect, onToggle],
  )

  return { focusIndex, handleKeyDown, setFocusIndex }
}
