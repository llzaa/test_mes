import type { ReportView, StockMovementsRow } from '../schemas'

// Re-export so existing imports (`from '../lib/filter-rows'`) keep working.
export type { ReportView }

const GROUP_TYPES: ReadonlySet<string> = new Set(['warehouse', 'project', 'nomenclature_group'])
const ITEM_TYPES: ReadonlySet<string> = new Set(['material', 'part', 'assembly'])

/**
 * «Рух» view: keep only positions (items) that had movement in the period
 * (`receipt_qty` or `issue_qty` > 0), their document children, and the ancestor
 * group rows — with group totals RECOMPUTED from the surviving items so a
 * group's numbers always equal the sum of its visible children, and groups with
 * no moved item dropped. Positions без руху далі живуть у вкладці «Залишки».
 *
 * Tree shape (any preset): group(s) → item (material/part/assembly) → document.
 * Items don't nest under items here, so a single "current item" pointer is
 * enough to attach documents to their parent.
 */
function filterMovedOnly(rows: StockMovementsRow[]): StockMovementsRow[] {
  const n = rows.length
  const keep = new Array<boolean>(n).fill(false)
  // Accumulated totals of moved descendants, keyed by group row index.
  const agg = new Map<number, { o: number; r: number; i: number; c: number; hit: boolean }>()
  const groupStack: { idx: number; level: number }[] = []
  let currentItemMoved = false

  for (let idx = 0; idx < n; idx++) {
    const row = rows[idx]
    if (row === undefined) continue
    while (groupStack.length > 0) {
      const top = groupStack[groupStack.length - 1]
      if (top !== undefined && top.level >= row.level) groupStack.pop()
      else break
    }

    if (GROUP_TYPES.has(row.group_type)) {
      agg.set(idx, { o: 0, r: 0, i: 0, c: 0, hit: false })
      groupStack.push({ idx, level: row.level })
      currentItemMoved = false
    } else if (ITEM_TYPES.has(row.group_type)) {
      currentItemMoved = Number(row.receipt_qty) > 0 || Number(row.issue_qty) > 0
      if (currentItemMoved) {
        keep[idx] = true
        const o = Number(row.opening_balance)
        const r = Number(row.receipt_qty)
        const i = Number(row.issue_qty)
        const c = Number(row.closing_balance)
        for (const g of groupStack) {
          const a = agg.get(g.idx)
          if (a) {
            a.o += o
            a.r += r
            a.i += i
            a.c += c
            a.hit = true
          }
        }
      }
    } else if (currentItemMoved) {
      // document — kept only when its parent item moved
      keep[idx] = true
    }
  }

  const out: StockMovementsRow[] = []
  for (let idx = 0; idx < n; idx++) {
    const row = rows[idx]
    if (row === undefined) continue
    if (GROUP_TYPES.has(row.group_type)) {
      const a = agg.get(idx)
      if (a?.hit) {
        out.push({
          ...row,
          opening_balance: String(a.o),
          receipt_qty: String(a.r),
          issue_qty: String(a.i),
          closing_balance: String(a.c),
        })
      }
    } else if (keep[idx]) {
      out.push(row)
    }
  }
  return out
}

export function filterRowsByView(rows: StockMovementsRow[], view: ReportView): StockMovementsRow[] {
  if (view === 'consumption') {
    return rows.filter((r) => Number.parseFloat(r.issue_qty) > 0)
  }
  if (view === 'balances') {
    return rows.filter((r) => Number.parseFloat(r.closing_balance) !== 0)
  }
  return filterMovedOnly(rows)
}
