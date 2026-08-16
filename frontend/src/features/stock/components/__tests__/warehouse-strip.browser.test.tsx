import { render } from 'vitest-browser-react'
import { expect, test, vi } from 'vitest'
import { userEvent } from 'vitest/browser'
import { WarehouseStrip } from '../warehouse-strip'
import type { WarehouseTotal } from '../../types'

const totals: WarehouseTotal[] = [
  { warehouse_id: null, warehouse_code: 'ALL', warehouse_name: 'Усі', quantity: 73 },
  { warehouse_id: 1, warehouse_code: 'WH-MAIN', warehouse_name: 'Головний', quantity: 28 },
  { warehouse_id: 2, warehouse_code: 'WH-SCRAP', warehouse_name: 'Обрізки', quantity: 14 },
]

test('renders chip per warehouse with quantity totals', async () => {
  const onChange = vi.fn()
  const screen = render(<WarehouseStrip totals={totals} selected={[]} onChange={onChange} />)

  await expect.element(screen.getByText('Усі')).toBeVisible()
  await expect.element(screen.getByText('73')).toBeVisible()
  await expect.element(screen.getByText('WH-MAIN')).toBeVisible()
  await expect.element(screen.getByText('28')).toBeVisible()
})

test('clicking warehouse chip calls onChange with id', async () => {
  const onChange = vi.fn()
  const screen = render(<WarehouseStrip totals={totals} selected={[]} onChange={onChange} />)

  await userEvent.click(screen.getByText('WH-MAIN').element())

  expect(onChange).toHaveBeenCalledWith([1])
})

test('clicking already-selected chip removes it (toggle)', async () => {
  const onChange = vi.fn()
  const screen = render(<WarehouseStrip totals={totals} selected={[1]} onChange={onChange} />)

  await userEvent.click(screen.getByText('WH-MAIN').element())

  expect(onChange).toHaveBeenCalledWith([])
})

test('clicking ALL clears selection', async () => {
  const onChange = vi.fn()
  const screen = render(<WarehouseStrip totals={totals} selected={[1, 2]} onChange={onChange} />)

  await userEvent.click(screen.getByText('Усі').element())

  expect(onChange).toHaveBeenCalledWith([])
})
