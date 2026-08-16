import { DocStatusBadge } from '@/components/documents/doc-status-badge'
import { expect, test } from 'vitest'
import { render } from 'vitest-browser-react'

test('renders "чернетка" label for draft status', async () => {
  const screen = render(<DocStatusBadge status="draft" />)
  await expect.element(screen.getByText('чернетка')).toBeVisible()
})

test('renders "проведено" label for posted status', async () => {
  const screen = render(<DocStatusBadge status="posted" />)
  await expect.element(screen.getByText('проведено')).toBeVisible()
})

test('posted status applies the posted color token', async () => {
  const screen = render(<DocStatusBadge status="posted" />)
  const span = screen.container.querySelector('span') as HTMLSpanElement
  expect(span.className).toContain('text-status-posted')
})
