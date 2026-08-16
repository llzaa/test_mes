import { describe, expect, it } from 'vitest'
import { filterRowsByView } from '../lib/filter-rows'
import type { StockMovementsRow } from '../schemas'

let seq = 0
const row = (over: Partial<StockMovementsRow>): StockMovementsRow => ({
  level: 0,
  group_type: 'warehouse',
  // biome-ignore lint/suspicious/noAssignInExpressions: terse unique id for fixtures
  group_id: (seq += 1),
  label: 'x',
  unit_code: 'шт',
  opening_balance: '0',
  receipt_qty: '0',
  issue_qty: '0',
  closing_balance: '0',
  drill_url: null,
  ...over,
})

// warehouse → material → document
const wh = (over: Partial<StockMovementsRow> = {}) =>
  row({ level: 0, group_type: 'warehouse', ...over })
const mat = (over: Partial<StockMovementsRow>) => row({ level: 1, group_type: 'material', ...over })
const doc = (over: Partial<StockMovementsRow> = {}) =>
  row({ level: 2, group_type: 'document', drill_url: '/stock-receipts/1', ...over })

describe('filterRowsByView — movements (тільки з рухом)', () => {
  it('drops no-movement items, keeps moved ones', () => {
    const rows = [
      wh(),
      mat({
        label: 'Moved',
        opening_balance: '5',
        receipt_qty: '30',
        issue_qty: '8',
        closing_balance: '27',
      }),
      mat({
        label: 'Idle',
        opening_balance: '10',
        receipt_qty: '0',
        issue_qty: '0',
        closing_balance: '10',
      }),
    ]
    const out = filterRowsByView(rows, 'movements')
    const labels = out.map((r) => r.label)
    expect(labels).toContain('Moved')
    expect(labels).not.toContain('Idle')
  })

  it('recomputes group total from moved items only (idle excluded)', () => {
    const rows = [
      wh({
        label: 'WH',
        opening_balance: '15',
        receipt_qty: '30',
        issue_qty: '8',
        closing_balance: '37',
      }),
      mat({
        label: 'Moved',
        opening_balance: '5',
        receipt_qty: '30',
        issue_qty: '8',
        closing_balance: '27',
      }),
      mat({
        label: 'Idle',
        opening_balance: '10',
        receipt_qty: '0',
        issue_qty: '0',
        closing_balance: '10',
      }),
    ]
    const out = filterRowsByView(rows, 'movements')
    const whOut = out.find((r) => r.group_type === 'warehouse')
    // Original WH closing was 37 (27 moved + 10 idle); after filter it equals the moved item only.
    expect(whOut).toMatchObject({
      opening_balance: '5',
      receipt_qty: '30',
      issue_qty: '8',
      closing_balance: '27',
    })
  })

  it('sums several moved items into the group total', () => {
    const rows = [
      wh({ label: 'WH' }),
      mat({ label: 'A', receipt_qty: '30', closing_balance: '30' }),
      mat({ label: 'B', issue_qty: '5', opening_balance: '5', closing_balance: '0' }),
    ]
    const out = filterRowsByView(rows, 'movements')
    const whOut = out.find((r) => r.group_type === 'warehouse')
    expect(whOut).toMatchObject({ receipt_qty: '30', issue_qty: '5', closing_balance: '30' })
  })

  it('keeps document rows under a moved item', () => {
    const rows = [
      wh(),
      mat({ label: 'Moved', receipt_qty: '5', closing_balance: '5' }),
      doc({ label: 'SR-1' }),
    ]
    const out = filterRowsByView(rows, 'movements')
    expect(out.map((r) => r.label)).toContain('SR-1')
  })

  it('drops a group whose items all have no movement', () => {
    const rows = [
      wh({ label: 'Empty' }),
      mat({ label: 'Idle', opening_balance: '10', closing_balance: '10' }),
    ]
    expect(filterRowsByView(rows, 'movements')).toHaveLength(0)
  })
})

describe('filterRowsByView — balances / consumption (без змін)', () => {
  it('consumption: only rows with issue_qty > 0', () => {
    const rows = [wh({ issue_qty: '0' }), wh({ issue_qty: '5' }), wh({ issue_qty: '3' })]
    expect(filterRowsByView(rows, 'consumption')).toHaveLength(2)
  })

  it('balances: only rows with non-zero closing_balance', () => {
    const rows = [
      wh({ closing_balance: '0' }),
      wh({ closing_balance: '10' }),
      wh({ closing_balance: '7' }),
    ]
    expect(filterRowsByView(rows, 'balances')).toHaveLength(2)
  })
})
