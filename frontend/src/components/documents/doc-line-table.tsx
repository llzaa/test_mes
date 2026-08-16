import { cn } from '@/lib/utils'
import { Trash2 } from 'lucide-react'
import type { InputHTMLAttributes, ReactNode } from 'react'

/**
 * Line-table primitives for in-editor document tables (MIN / GR / PR / SR).
 *
 * Density: tight 8×14 padding per mockup `docTable`
 * (`MES Design System/ui_kits/mes-app/components/DocCommon.jsx:388`).
 * For list-page tables (12×16 default density), see DocListPage.
 *
 * The wrapper renders a `<table>` directly (not the shared ui/Table) because
 * line tables sit inside form columns at a known width and don't need the
 * overflow-x-auto container that ui/Table adds.
 */

interface DocLineTableProps {
  children: ReactNode
  className?: string
}

export function DocLineTable({ children, className }: DocLineTableProps) {
  return (
    <table
      data-slot="doc-line-table"
      className={cn('w-full border-separate border-spacing-0 font-sans text-xs', className)}
    >
      {children}
    </table>
  )
}

interface DocLineTableHeadProps {
  /** Column headers in order. Each header label is rendered uppercase 10px. */
  columns: readonly { key: string; label: ReactNode; align?: 'left' | 'right' | 'center' }[]
  /** True if the table renders a trailing icon-button column (delete, etc). */
  hasActions?: boolean
}

export function DocLineTableHead({ columns, hasActions }: DocLineTableHeadProps) {
  return (
    <thead>
      <tr>
        {columns.map((c) => (
          <th
            key={c.key}
            scope="col"
            className={cn(
              'border-b border-border-light bg-secondary px-3.5 py-2 text-[10px] font-semibold uppercase leading-tight tracking-[0.1em] text-text-secondary',
              c.align === 'right' && 'text-right',
              c.align === 'center' && 'text-center',
              !c.align && 'text-left',
            )}
          >
            {c.label}
          </th>
        ))}
        {hasActions && (
          <th
            scope="col"
            className="border-b border-border-light bg-secondary px-2 py-2"
            aria-label="Дії"
          />
        )}
      </tr>
    </thead>
  )
}

interface DocLineTableRowProps {
  children: ReactNode
  /** Render in readonly look — slightly muted text. */
  readonly?: boolean
  className?: string
}

export function DocLineTableRow({ children, readonly, className }: DocLineTableRowProps) {
  return (
    <tr
      data-readonly={readonly ? 'true' : 'false'}
      className={cn('border-b border-border', readonly && '[&_td]:text-text-secondary', className)}
    >
      {children}
    </tr>
  )
}

interface DocLineTableCellProps {
  children: ReactNode
  align?: 'left' | 'right' | 'center'
  mono?: boolean
  className?: string
}

export function DocLineTableCell({ children, align, mono, className }: DocLineTableCellProps) {
  return (
    <td
      className={cn(
        'px-3.5 py-2 align-middle text-xs text-text-primary',
        align === 'right' && 'text-right',
        align === 'center' && 'text-center',
        mono && 'font-mono tabular-nums',
        className,
      )}
    >
      {children}
    </td>
  )
}

interface DocLineTableEmptyProps {
  message: string
  /** Number of columns to span (must match `<DocLineTableHead>` column count plus actions). */
  colSpan: number
}

export function DocLineTableEmpty({ message, colSpan }: DocLineTableEmptyProps) {
  return (
    <tr>
      <td colSpan={colSpan} className="px-3.5 py-8 text-center text-xs text-text-muted">
        {message}
      </td>
    </tr>
  )
}

type DocInlineInputProps = InputHTMLAttributes<HTMLInputElement>

/**
 * Borderless inline input for line-table cells. No background, no visible
 * border at rest — feels like the cell itself is editable. Focus shows the
 * lime focus ring globally via the `:focus-visible` rule in `theme.css`.
 */
export function DocInlineInput({ className, ...props }: DocInlineInputProps) {
  return (
    <input
      type="text"
      className={cn(
        'w-full rounded border border-transparent bg-transparent px-1.5 py-1 font-sans text-xs text-text-primary outline-none transition-colors focus:border-border hover:border-border disabled:cursor-not-allowed disabled:opacity-60',
        className,
      )}
      {...props}
    />
  )
}

type DocNumInputProps = InputHTMLAttributes<HTMLInputElement>

/**
 * Right-aligned numeric input for line-table cells. Mono, tabular-nums,
 * weight 600 — matches mockup `docTable.numInput` (Mockup font 12.5px
 * but rounded to 12 here for design-system consistency).
 */
export function DocNumInput({ className, ...props }: DocNumInputProps) {
  return (
    <input
      type="number"
      inputMode="numeric"
      className={cn(
        'w-full rounded border border-border bg-transparent px-2 py-1 text-right font-mono text-xs font-semibold tabular-nums text-text-primary outline-none transition-colors hover:border-border-light focus:border-accent disabled:cursor-not-allowed disabled:opacity-60',
        className,
      )}
      {...props}
    />
  )
}

interface DocLineDeleteButtonProps {
  onClick: () => void
  disabled?: boolean
  label?: string
}

export function DocLineDeleteButton({
  onClick,
  disabled,
  label = 'Видалити рядок',
}: DocLineDeleteButtonProps) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-label={label}
      className="inline-flex size-7 cursor-pointer items-center justify-center rounded border-0 bg-transparent text-text-muted transition-colors hover:bg-secondary hover:text-destructive disabled:cursor-not-allowed disabled:opacity-30"
    >
      <Trash2 aria-hidden className="size-3.5" />
    </button>
  )
}
