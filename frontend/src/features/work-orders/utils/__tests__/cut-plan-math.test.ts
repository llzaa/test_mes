import { describe, expect, it } from 'vitest'
import type { EditableLot, JoinedPart } from '../../types/cut-plan-edit'
import {
  applyJoinsToLot,
  availableRemnant,
  borrowedOf,
  computeTaskCounts,
  partCodeOf,
  placementsOf,
  rebuildLot,
  remnantOf,
  scrapOf,
} from '../cut-plan-math'

const makeLot = (overrides: Partial<EditableLot> = {}): EditableLot => ({
  id: 'SL-001',
  sourceKind: 'lot',
  sourceId: 1,
  sourceLengthMm: 6000,
  kerfMm: 3,
  segments: [],
  ...overrides,
})

describe('rebuildLot', () => {
  it('computes remnant from placements + kerf', () => {
    const lot = makeLot()
    const placements = [
      {
        kind: 'placement' as const,
        label: 'P1',
        size: 1000,
        partKey: 'P-1',
        partName: 'P-1 Стійка',
        partId: 11,
      },
      {
        kind: 'placement' as const,
        label: 'P2',
        size: 2000,
        partKey: 'P-1',
        partName: 'P-1 Стійка',
        partId: 11,
      },
    ]
    const rebuilt = rebuildLot(lot, placements, { kerf: 3 })
    // 6000 - 1000 - 2000 - 2*3 = 2994
    expect(remnantOf(rebuilt)).toBe(2994)
    expect(placementsOf(rebuilt)).toHaveLength(2)
  })

  it('caps remnant at zero when over-packed', () => {
    const lot = makeLot()
    const placements = [
      {
        kind: 'placement' as const,
        label: 'P1',
        size: 7000,
        partKey: 'P-1',
        partName: 'P-1',
        partId: 11,
      },
    ]
    const rebuilt = rebuildLot(lot, placements, { kerf: 3 })
    expect(remnantOf(rebuilt)).toBe(0)
  })

  it('preserves scrap when explicit', () => {
    const lot = makeLot()
    const placements = [
      {
        kind: 'placement' as const,
        label: 'P1',
        size: 1000,
        partKey: 'P-1',
        partName: 'P-1',
        partId: 11,
      },
    ]
    const rebuilt = rebuildLot(lot, placements, { kerf: 3, scrap: 100 })
    expect(scrapOf(rebuilt)).toBe(100)
    // 6000 - 1000 - 3 - 100 = 4897
    expect(remnantOf(rebuilt)).toBe(4897)
  })

  it('clamps negative kerf to zero', () => {
    const lot = makeLot()
    const placements = [
      {
        kind: 'placement' as const,
        label: 'P1',
        size: 1000,
        partKey: 'P-1',
        partName: 'P-1',
        partId: 11,
      },
    ]
    const rebuilt = rebuildLot(lot, placements, { kerf: -5 })
    expect(rebuilt.kerfMm).toBe(0)
    expect(remnantOf(rebuilt)).toBe(5000) // 6000 - 1000 - 0*kerf
  })
})

describe('applyJoinsToLot', () => {
  it('returns lot unchanged when no joins reference it', () => {
    const lot = makeLot({
      segments: [
        {
          kind: 'placement',
          label: 'P1',
          size: 1000,
          partKey: 'P-1',
          partName: 'P-1',
          partId: 11,
        },
        { kind: 'remnant', label: 'R', size: 4997 },
      ],
    })
    const view = applyJoinsToLot(lot, [])
    expect(view).toEqual(lot)
  })

  it('subtracts borrowed pieces from remnant', () => {
    const lot = makeLot({
      segments: [
        {
          kind: 'placement',
          label: 'P1',
          size: 1000,
          partKey: 'P-1',
          partName: 'P-1',
          partId: 11,
        },
        { kind: 'remnant', label: 'R', size: 4997 },
      ],
    })
    const joins = [
      {
        id: 'J1',
        partKey: 'P-2',
        partName: 'P-2 Стійка',
        partId: 12,
        pieces: [{ fromLot: 'SL-001', size: 800 }],
      },
    ]
    const view = applyJoinsToLot(lot, joins)
    expect(remnantOf(view)).toBe(4194) // 4997 - 800 - 3 (kerf for borrowed cut)
    const borrowed = borrowedOf(view)
    expect(borrowed).toHaveLength(1)
    expect(borrowed[0]?.size).toBe(800)
  })

  it('aggregates multiple joins referencing same lot', () => {
    const lot = makeLot({
      segments: [{ kind: 'remnant', label: 'R', size: 4997 }],
    })
    const joins: JoinedPart[] = [
      {
        id: 'J1',
        partKey: 'P-2',
        partName: 'P-2',
        partId: 12,
        pieces: [{ fromLot: 'SL-001', size: 800 }],
      },
      {
        id: 'J2',
        partKey: 'P-3',
        partName: 'P-3',
        partId: 13,
        pieces: [{ fromLot: 'SL-001', size: 400 }],
      },
    ]
    const view = applyJoinsToLot(lot, joins)
    expect(borrowedOf(view).length).toBe(2)
    expect(remnantOf(view)).toBe(4997 - 800 - 400 - 2 * 3) // 3791 (2 borrowed × kerf=3)
  })

  it('subtracts kerf for borrowed pieces (length conservation parity with backend)', () => {
    const lot = makeLot({
      sourceLengthMm: 6000,
      kerfMm: 3,
      segments: [
        {
          kind: 'placement',
          label: 'P1',
          size: 1000,
          partKey: 'P-1',
          partName: 'P-1',
          partId: 11,
        },
        { kind: 'remnant', label: 'R', size: 4997 }, // 6000 - 1000 - 3
      ],
    })
    const joins: JoinedPart[] = [
      {
        id: 'J1',
        partKey: 'P-2',
        partName: 'P-2',
        partId: 12,
        pieces: [{ fromLot: 'SL-001', size: 800 }],
      },
    ]
    const view = applyJoinsToLot(lot, joins)
    // remnant = 4997 - 800 - 3(kerf for the borrowed cut) = 4194
    expect(remnantOf(view)).toBe(4194)
  })
})

describe('computeTaskCounts', () => {
  it('aggregates placements by partKey', () => {
    const lots: EditableLot[] = [
      makeLot({
        segments: [
          {
            kind: 'placement',
            label: 'P1',
            size: 1000,
            partKey: 'P-1',
            partName: 'P-1',
            partId: 11,
          },
          {
            kind: 'placement',
            label: 'P2',
            size: 1500,
            partKey: 'P-2',
            partName: 'P-2',
            partId: 12,
          },
          {
            kind: 'placement',
            label: 'P3',
            size: 1500,
            partKey: 'P-2',
            partName: 'P-2',
            partId: 12,
          },
        ],
      }),
    ]
    const { counts } = computeTaskCounts(lots, [])
    expect(counts['P-1']).toBe(1)
    expect(counts['P-2']).toBe(2)
  })

  it('includes joined parts in counts', () => {
    const lots: EditableLot[] = [makeLot()]
    const joins = [
      {
        id: 'J1',
        partKey: 'P-3',
        partName: 'P-3',
        partId: 13,
        pieces: [
          { fromLot: 'SL-001', size: 500 },
          { fromLot: 'SL-001', size: 500 },
        ],
      },
    ]
    const { counts } = computeTaskCounts(lots, joins)
    expect(counts['P-3']).toBe(1)
  })

  it('computes mean length per part in norms', () => {
    const lots: EditableLot[] = [
      makeLot({
        segments: [
          {
            kind: 'placement',
            label: 'P1',
            size: 1000,
            partKey: 'P-1',
            partName: 'P-1',
            partId: 11,
          },
          {
            kind: 'placement',
            label: 'P2',
            size: 2000,
            partKey: 'P-1',
            partName: 'P-1',
            partId: 11,
          },
        ],
      }),
    ]
    const { norms } = computeTaskCounts(lots, [])
    expect(norms['P-1']).toBe(1500) // (1000 + 2000) / 2
  })
})

describe('availableRemnant', () => {
  it('returns lot remnant when no joins reference it', () => {
    const lot = makeLot({
      segments: [
        {
          kind: 'placement',
          label: 'P1',
          size: 1000,
          partKey: 'P-1',
          partName: 'P-1',
          partId: 11,
        },
        { kind: 'remnant', label: 'R', size: 4997 },
      ],
    })
    expect(availableRemnant(lot, [])).toBe(4997)
  })

  it('subtracts join pieces taken from this lot', () => {
    const lot = makeLot({
      segments: [{ kind: 'remnant', label: 'R', size: 4997 }],
    })
    const joins = [
      {
        id: 'J1',
        partKey: 'P-2',
        partName: 'P-2',
        partId: 12,
        pieces: [{ fromLot: 'SL-001', size: 800 }],
      },
    ]
    expect(availableRemnant(lot, joins)).toBe(4194) // 4997 - 800 - 3 (kerf)
  })
})

describe('partCodeOf', () => {
  it('returns partKey when set', () => {
    expect(
      partCodeOf({
        kind: 'placement',
        label: 'P1',
        size: 100,
        partKey: 'P-1',
        partName: 'X',
        partId: 1,
      }),
    ).toBe('P-1')
  })

  it('falls back to first token of partName', () => {
    expect(
      partCodeOf({
        kind: 'placement',
        label: 'P1',
        size: 100,
        partKey: null,
        partName: 'P-7 Деталь',
        partId: 1,
      }),
    ).toBe('P-7')
  })

  it('returns null for non-placement segments', () => {
    expect(partCodeOf({ kind: 'remnant', label: 'R', size: 100 })).toBeNull()
  })

  it("returns '?' when partKey null and partName empty", () => {
    expect(
      partCodeOf({
        kind: 'placement',
        label: 'P1',
        size: 100,
        partKey: null,
        partName: '',
        partId: 1,
      }),
    ).toBe('?')
  })
})
