import { describe, expect, it, vi } from 'vitest'
import { render } from 'vitest-browser-react'
import type { EditableLot } from '../../../types/cut-plan-edit'
import { EditableCutPlanBar } from '../editable-cut-plan-bar'

const makeLot = (overrides: Partial<EditableLot> = {}): EditableLot => ({
  id: 'SL-001',
  sourceKind: 'lot',
  sourceId: 1,
  sourceLengthMm: 6000,
  kerfMm: 3,
  segments: [
    {
      kind: 'placement',
      label: 'P1',
      size: 1000,
      partKey: 'P-101',
      partName: 'P-101 Стійка',
      partId: 101,
    },
    {
      kind: 'placement',
      label: 'P2',
      size: 1500,
      partKey: 'P-101',
      partName: 'P-101 Стійка',
      partId: 101,
    },
    { kind: 'remnant', label: 'R', size: 3491 }, // 6000 - 1000 - 1500 - 2*3 - 3
    { kind: 'scrap', label: 'S', size: 3 },
  ],
  ...overrides,
})

describe('EditableCutPlanBar', () => {
  it('renders placement, remnant and scrap segments', async () => {
    const screen = render(
      <EditableCutPlanBar
        lot={makeLot()}
        joinedParts={[]}
        selectedLabel={null}
        onSelectSeg={() => {}}
        onResize={() => {}}
        onClickRemnant={() => {}}
      />,
    )
    await expect.element(screen.getByText('P1')).toBeInTheDocument()
    await expect.element(screen.getByText('P2')).toBeInTheDocument()
    const bars = screen.container.querySelectorAll('[data-segment="remnant"]')
    expect(bars.length).toBe(1)
  })

  it('calls onSelectSeg when placement clicked', async () => {
    const onSelect = vi.fn()
    const screen = render(
      <EditableCutPlanBar
        lot={makeLot()}
        joinedParts={[]}
        selectedLabel={null}
        onSelectSeg={onSelect}
        onResize={() => {}}
        onClickRemnant={() => {}}
      />,
    )
    await screen.getByText('P1').click()
    expect(onSelect).toHaveBeenCalledWith('P1')
  })

  it('calls onClickRemnant when remnant clicked', async () => {
    const onRemnantClick = vi.fn()
    const screen = render(
      <EditableCutPlanBar
        lot={makeLot()}
        joinedParts={[]}
        selectedLabel={null}
        onSelectSeg={() => {}}
        onResize={() => {}}
        onClickRemnant={onRemnantClick}
      />,
    )
    const remnant = screen.container.querySelector('[data-segment="remnant"]')
    expect(remnant).not.toBeNull()
    ;(remnant as HTMLElement).click()
    expect(onRemnantClick).toHaveBeenCalled()
  })

  it('renders borrowed segments when joins reference this lot', async () => {
    const lot = makeLot()
    const screen = render(
      <EditableCutPlanBar
        lot={lot}
        joinedParts={[
          {
            id: 'J1',
            partKey: 'P-102',
            partName: 'P-102 Підкос',
            partId: 102,
            pieces: [{ fromLot: 'SL-001', size: 800 }],
          },
        ]}
        selectedLabel={null}
        onSelectSeg={() => {}}
        onResize={() => {}}
        onClickRemnant={() => {}}
      />,
    )
    const borrowed = screen.container.querySelectorAll('[data-segment="borrowed"]')
    expect(borrowed.length).toBe(1)
  })
})
