import { Link } from '@tanstack/react-router'
import { ChevronRight } from 'lucide-react'
import { memo, useMemo, useState } from 'react'

import { EmptyState } from '@/components/ui/empty-state'
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from '@/components/ui/table'
import { ExpandCollapseToolbar } from '@/features/deficits/components/deficit-view-chrome'
import { formatQuantity } from '@/lib/format'
import { messages } from '@/lib/i18n/messages'
import { cn } from '@/lib/utils'

import type { ReportView } from './lib/filter-rows'
import type { StockMovementsRow } from './schemas'

interface Props {
  rows: StockMovementsRow[]
  view?: ReportView
}

type NumColKey = 'opening' | 'receipt' | 'issue' | 'closing'

/** Numeric column specs — header label, value accessor, zero handling. */
const NUM_COLS: Record<
  NumColKey,
  { label: string; value: (r: StockMovementsRow) => string; hideZero: boolean; strong?: boolean }
> = {
  opening: {
    label: messages.reports.columns.opening,
    value: (r) => r.opening_balance,
    hideZero: true,
  },
  receipt: { label: messages.reports.columns.receipt, value: (r) => r.receipt_qty, hideZero: true },
  issue: { label: messages.reports.columns.issue, value: (r) => r.issue_qty, hideZero: true },
  closing: {
    label: messages.reports.columns.balance,
    value: (r) => r.closing_balance,
    hideZero: false,
    strong: true,
  },
}

/** Which numeric columns each view shows (movements = full ОСВ; others trimmed). */
const COLS_BY_VIEW: Record<ReportView, NumColKey[]> = {
  movements: ['opening', 'receipt', 'issue', 'closing'],
  balances: ['closing'],
  consumption: ['issue'],
}

/** Summary rows (warehouse/project/group) — shaded + bold; leaf documents — muted. */
const GROUP_ROW_TYPES: ReadonlySet<string> = new Set(['warehouse', 'project', 'nomenclature_group'])
/** Position rows (the items whose children are documents). */
const ITEM_ROW_TYPES: ReadonlySet<string> = new Set(['material', 'part', 'assembly'])

function rowKey(row: StockMovementsRow, idx: number): string {
  return `${row.level}-${row.group_type}-${row.group_id ?? 'null'}-${idx}`
}

/**
 * Format a numeric cell. Unit lives in its own column now, so this renders the
 * number only — grouped + 0..3 fraction digits (штуки лишаються цілими, кг не
 * обрізаються). Empty string when `hideZero` and the value is zero.
 */
function fmtNum(value: string, hideZero: boolean): string {
  const n = Number(value)
  if (hideZero && n === 0) return ''
  return formatQuantity(n)
}

function ReportTableImpl({ rows, view = 'movements' }: Props) {
  // Two independent expansion sets so the natural default (groups open,
  // documents hidden) needs no per-row bookkeeping and survives row changes:
  //  • collapsedGroups — group rows the user folded shut (default: none → open).
  //  • openDocs        — item rows whose documents are revealed (default: none
  //                      → documents hidden, opened on demand per position).
  const [collapsedGroups, setCollapsedGroups] = useState<Set<string>>(new Set())
  const [openDocs, setOpenDocs] = useState<Set<string>>(new Set())
  const numCols = COLS_BY_VIEW[view]

  // Keys of group rows and of item rows that actually have document children
  // (so childless items show no dead chevron). idx matches the visible traversal.
  const { groupKeys, hasChildren } = useMemo(() => {
    const gk: string[] = []
    const hc = new Set<string>()
    rows.forEach((row, idx) => {
      const key = rowKey(row, idx)
      if (GROUP_ROW_TYPES.has(row.group_type)) gk.push(key)
      const next = rows[idx + 1]
      if (next !== undefined && next.level > row.level) hc.add(key)
    })
    return { groupKeys: gk, hasChildren: hc }
  }, [rows])

  // Visible rows (O(n×depth) pre-order traversal). A row hides when an ancestor
  // group is collapsed; a document additionally hides unless its parent item is
  // in openDocs. Memoised so it only recomputes on row/expansion changes.
  const visible = useMemo(() => {
    const out: { row: StockMovementsRow; key: string }[] = []
    const ancestors: { level: number; key: string; isGroup: boolean }[] = []
    rows.forEach((row, idx) => {
      while (ancestors.length > 0) {
        const top = ancestors[ancestors.length - 1]
        if (top !== undefined && top.level >= row.level) ancestors.pop()
        else break
      }
      const key = rowKey(row, idx)
      let hidden = ancestors.some((a) => a.isGroup && collapsedGroups.has(a.key))
      if (row.group_type === 'document') {
        const parent = ancestors[ancestors.length - 1]
        if (parent === undefined || !openDocs.has(parent.key)) hidden = true
      }
      if (!hidden) out.push({ row, key })
      ancestors.push({ level: row.level, key, isGroup: GROUP_ROW_TYPES.has(row.group_type) })
    })
    return out
  }, [rows, collapsedGroups, openDocs])

  // "Розгорнути все" expands the hierarchy down to positions but stops before
  // documents (rarely wanted en masse): groups open, docs hidden.
  const canExpand = collapsedGroups.size > 0 || openDocs.size > 0
  // "Згорнути все" folds every group; enabled while any group is open.
  const canCollapse = groupKeys.some((k) => !collapsedGroups.has(k)) || openDocs.size > 0

  const toggleGroup = (key: string) =>
    setCollapsedGroups((prev) => {
      const next = new Set(prev)
      next.has(key) ? next.delete(key) : next.add(key)
      return next
    })
  const toggleDocs = (key: string) =>
    setOpenDocs((prev) => {
      const next = new Set(prev)
      next.has(key) ? next.delete(key) : next.add(key)
      return next
    })
  const expandAll = () => {
    setCollapsedGroups(new Set())
    setOpenDocs(new Set())
  }
  const collapseAll = () => {
    setCollapsedGroups(new Set(groupKeys))
    setOpenDocs(new Set())
  }

  if (rows.length === 0) {
    return <EmptyState title={messages.reports.empty} />
  }

  return (
    <>
      <ExpandCollapseToolbar
        onExpandAll={expandAll}
        onCollapseAll={collapseAll}
        canExpand={canExpand}
        canCollapse={canCollapse}
      />
      <div className="overflow-hidden rounded-md border border-border bg-card">
        <Table>
          <TableHeader className="sticky top-0 bg-secondary">
            <TableRow>
              <TableHead>{messages.reports.columns.name}</TableHead>
              <TableHead className="w-16">{messages.reports.columns.unit}</TableHead>
              {numCols.map((col, i) => (
                <TableHead
                  key={col}
                  className={cn('w-32 text-right', i === 0 && 'border-l border-border')}
                >
                  {NUM_COLS[col].label}
                </TableHead>
              ))}
            </TableRow>
          </TableHeader>
          <TableBody>
            {visible.map(({ row, key }) => {
              const isGroupRow = GROUP_ROW_TYPES.has(row.group_type)
              const isItemRow = ITEM_ROW_TYPES.has(row.group_type)
              const isDocRow = row.group_type === 'document'
              const isExpandable = !isDocRow && hasChildren.has(key)
              // Groups are open by default; item documents are hidden by default.
              const isExpanded = isGroupRow ? !collapsedGroups.has(key) : openDocs.has(key)
              const onToggle = isGroupRow ? () => toggleGroup(key) : () => toggleDocs(key)
              return (
                <TableRow
                  key={key}
                  className={cn(
                    isGroupRow && 'bg-secondary/40 font-medium',
                    isDocRow && 'text-xs text-muted-foreground',
                  )}
                >
                  <TableCell>
                    <div
                      style={{ paddingLeft: `${row.level * 1.5}rem` }}
                      className="flex items-center gap-1.5"
                    >
                      {isExpandable ? (
                        <button
                          type="button"
                          onClick={onToggle}
                          aria-label={isExpanded ? 'Згорнути' : 'Розгорнути'}
                          aria-expanded={isExpanded}
                          className="inline-flex size-4 items-center justify-center text-muted-foreground transition-colors hover:text-foreground"
                        >
                          <ChevronRight
                            className={cn(
                              'size-3.5 transition-transform',
                              isExpanded && 'rotate-90',
                            )}
                          />
                        </button>
                      ) : (
                        <span className="inline-block size-4" aria-hidden />
                      )}
                      {row.drill_url ? (
                        // type-cast: TanStack Router types `to` as a known route literal,
                        // but drill_url is a dynamic string from the backend. Using `as never`
                        // is the pragmatic Phase 1 workaround — avoids verbose per-type branching.
                        // Backend returns no trailing slash; append `/` to satisfy trailingSlash:'always'.
                        <Link
                          to={`${row.drill_url}/` as never}
                          className="text-accent hover:underline"
                        >
                          {row.label}
                        </Link>
                      ) : (
                        <span>{row.label}</span>
                      )}
                    </div>
                  </TableCell>
                  {/* Unit — own column now (not appended to every number). Blank
                      on mixed-unit group rows, where the backend exposes no unit. */}
                  <TableCell className="text-muted-foreground">{row.unit_code ?? ''}</TableCell>
                  {numCols.map((col, i) => {
                    const spec = NUM_COLS[col]
                    return (
                      <TableCell
                        key={col}
                        className={cn(
                          'text-right font-mono tabular-nums',
                          i === 0 && 'border-l border-border',
                          spec.strong && 'font-medium',
                        )}
                      >
                        {fmtNum(spec.value(row), spec.hideZero)}
                      </TableCell>
                    )
                  })}
                </TableRow>
              )
            })}
          </TableBody>
        </Table>
      </div>
    </>
  )
}

// Memoised: with a stable `rows` reference from the page, the table skips
// re-render when the page re-renders for unrelated reasons (e.g. the
// keep-previous-data dim toggle).
export const ReportTable = memo(ReportTableImpl)
