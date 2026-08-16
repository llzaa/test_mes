import { render } from 'vitest-browser-react'
import { expect, test, vi } from 'vitest'
import { userEvent } from 'vitest/browser'
import { StockTable } from '../stock-table'
import type { StockListItem } from '../../types'

const items: StockListItem[] = [
  {
    key: 'part:KOZV-DET-256:1:0',
    item_type: 'part',
    code: 'KOZV-DET-256',
    name: 'Деталь 256',
    size_mm: null,
    warehouse_id: 1,
    warehouse_code: 'WH-MAIN',
    warehouse_name: 'Головний',
    quantity: 13,
  },
  {
    key: 'material:MAT-LIST-T6:1:6000',
    item_type: 'material',
    code: 'MAT-LIST-T6',
    name: 'Лист t6 C245',
    size_mm: 6000,
    warehouse_id: 1,
    warehouse_code: 'WH-MAIN',
    warehouse_name: 'Головний',
    quantity: 12,
  },
]

test('StockTable renders 5 columns (no Type column) with type marker as row strip and uppercase prefix', async () => {
  const screen = render(
    <StockTable
      items={items}
      expandedKey={null}
      onRowExpand={() => {}}
      renderExpand={() => null}
      sortBy="warehouse"
      sortDir="asc"
      onSortChange={() => {}}
    />,
  )

  // Column headers — Тип removed
  await expect.element(screen.getByText('Код')).toBeVisible()
  await expect.element(screen.getByText('Назва')).toBeVisible()
  await expect.element(screen.getByText('Розмір')).toBeVisible()
  await expect.element(screen.getByText('Склад')).toBeVisible()
  await expect.element(screen.getByText('Кількість')).toBeVisible()

  // Type prefix labels are visible (uppercase, near code) — exact match avoids
  // collision with row names like "Деталь 256" which contain the same substring.
  await expect.element(screen.getByText('Деталь', { exact: true })).toBeVisible()
  await expect.element(screen.getByText('Матеріал', { exact: true })).toBeVisible()

  // Cell contents
  await expect.element(screen.getByText('Деталь 256')).toBeVisible()
  await expect.element(screen.getByText('Лист t6 C245')).toBeVisible()
  await expect.element(screen.getByText('6000 mm')).toBeVisible()
  await expect.element(screen.getByText('13')).toBeVisible()
  await expect.element(screen.getByText('12')).toBeVisible()
})

test('clicking a sortable header calls onSortChange', async () => {
  const onSortChange = vi.fn()
  const screen = render(
    <StockTable
      items={items}
      expandedKey={null}
      onRowExpand={() => {}}
      renderExpand={() => null}
      sortBy="warehouse"
      sortDir="asc"
      onSortChange={onSortChange}
    />,
  )
  await userEvent.click(screen.getByText('Кількість').element())
  expect(onSortChange).toHaveBeenCalledWith({ sort_by: 'quantity', sort_dir: 'asc' })
})

test('clicking the active sort header toggles direction', async () => {
  const onSortChange = vi.fn()
  const screen = render(
    <StockTable
      items={items}
      expandedKey={null}
      onRowExpand={() => {}}
      renderExpand={() => null}
      sortBy="warehouse"
      sortDir="asc"
      onSortChange={onSortChange}
    />,
  )
  await userEvent.click(screen.getByText('Склад').element())
  expect(onSortChange).toHaveBeenCalledWith({ sort_by: 'warehouse', sort_dir: 'desc' })
})
