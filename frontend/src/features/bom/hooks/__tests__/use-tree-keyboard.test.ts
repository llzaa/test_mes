import { describe, expect, it } from 'vitest'
import { computeNextKeyboardAction } from '../use-tree-keyboard'

const rows = [
  { key: 'asm:1', kind: 'asm' as const, hasChildren: true, isExpanded: false },
  { key: 'asm:2', kind: 'asm' as const, hasChildren: false, isExpanded: false },
] as const

describe('computeNextKeyboardAction', () => {
  it('ArrowDown moves focus to the next row', () => {
    expect(computeNextKeyboardAction({ key: 'ArrowDown' }, rows, 0)).toEqual({
      type: 'focus',
      index: 1,
    })
  })

  it('ArrowDown at the last row is a no-op', () => {
    expect(computeNextKeyboardAction({ key: 'ArrowDown' }, rows, 1)).toBeNull()
  })

  it('ArrowUp at the first row is a no-op', () => {
    expect(computeNextKeyboardAction({ key: 'ArrowUp' }, rows, 0)).toBeNull()
  })

  it('ArrowUp moves focus to the previous row', () => {
    expect(computeNextKeyboardAction({ key: 'ArrowUp' }, rows, 1)).toEqual({
      type: 'focus',
      index: 0,
    })
  })

  it('ArrowRight on a collapsed expandable row returns toggle', () => {
    expect(computeNextKeyboardAction({ key: 'ArrowRight' }, rows, 0)).toEqual({
      type: 'toggle',
      index: 0,
    })
  })

  it('ArrowRight on a leaf row is a no-op', () => {
    expect(computeNextKeyboardAction({ key: 'ArrowRight' }, rows, 1)).toBeNull()
  })

  it('ArrowLeft on an expanded row returns toggle', () => {
    const expandedRows = [{ ...rows[0], isExpanded: true }, rows[1]] as const
    expect(computeNextKeyboardAction({ key: 'ArrowLeft' }, expandedRows, 0)).toEqual({
      type: 'toggle',
      index: 0,
    })
  })

  it('Enter selects the current row', () => {
    expect(computeNextKeyboardAction({ key: 'Enter' }, rows, 1)).toEqual({
      type: 'select',
      index: 1,
    })
  })

  it('Space selects the current row', () => {
    expect(computeNextKeyboardAction({ key: ' ' }, rows, 1)).toEqual({
      type: 'select',
      index: 1,
    })
  })

  it('Home jumps to the first row', () => {
    expect(computeNextKeyboardAction({ key: 'Home' }, rows, 1)).toEqual({
      type: 'focus',
      index: 0,
    })
  })

  it('End jumps to the last row', () => {
    expect(computeNextKeyboardAction({ key: 'End' }, rows, 0)).toEqual({
      type: 'focus',
      index: 1,
    })
  })

  it('Home at the first row is a no-op', () => {
    expect(computeNextKeyboardAction({ key: 'Home' }, rows, 0)).toBeNull()
  })

  it('returns null for unhandled keys', () => {
    expect(computeNextKeyboardAction({ key: 'a' }, rows, 0)).toBeNull()
    expect(computeNextKeyboardAction({ key: 'Tab' }, rows, 0)).toBeNull()
  })

  it('returns null when focusIndex is out of bounds', () => {
    expect(computeNextKeyboardAction({ key: 'ArrowDown' }, rows, 99)).toBeNull()
  })
})
