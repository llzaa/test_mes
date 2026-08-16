import { StatusFilterPills } from '@/components/documents/status-filter-pills'
import { expect, test, vi } from 'vitest'
import { render } from 'vitest-browser-react'

test('renders all / draft / posted by default (no cancelled per rule 11)', async () => {
  const screen = render(<StatusFilterPills value="all" onChange={() => {}} />)

  await expect.element(screen.getByText('Усі')).toBeVisible()
  await expect.element(screen.getByText('Чернетка')).toBeVisible()
  await expect.element(screen.getByText('Проведено')).toBeVisible()

  // Cancelled is intentionally excluded.
  const cancelled = screen.container.querySelector('button[data-value="cancelled"]')
  expect(cancelled).toBeNull()
})

test('clicking a button fires onChange with the matching value', async () => {
  const onChange = vi.fn()
  const screen = render(<StatusFilterPills value="all" onChange={onChange} />)

  const draftBtn = (await screen
    .getByRole('button', { name: 'Чернетка' })
    .element()) as HTMLButtonElement
  draftBtn.click()

  expect(onChange).toHaveBeenCalledWith('draft')
})

test('active button has data-active="true"', async () => {
  const screen = render(<StatusFilterPills value="posted" onChange={() => {}} />)

  const postedBtn = (await screen
    .getByRole('button', { name: 'Проведено' })
    .element()) as HTMLButtonElement
  expect(postedBtn.dataset.active).toBe('true')

  const allBtn = (await screen.getByRole('button', { name: 'Усі' }).element()) as HTMLButtonElement
  expect(allBtn.dataset.active).toBe('false')
})
