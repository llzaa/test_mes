import { DocStatusRail } from '@/components/documents/doc-status-rail'
import { afterEach, expect, test, vi } from 'vitest'
import { render } from 'vitest-browser-react'

afterEach(() => {
  vi.clearAllMocks()
})

test('draft status renders save-draft + post + delete buttons', async () => {
  const screen = render(<DocStatusRail status="draft" docNumber="НВ-NEW" />)

  await expect.element(screen.getByText('Зберегти і провести')).toBeVisible()
  await expect.element(screen.getByText('Зберегти чернетку')).toBeVisible()
  await expect.element(screen.getByText('Видалити')).toBeVisible()
})

test('posted status renders only the unpost button', async () => {
  const screen = render(<DocStatusRail status="posted" docNumber="НВ-K01" />)

  await expect.element(screen.getByText('Розпровести')).toBeVisible()

  const saveBtn = screen.container.querySelector('[data-slot="save-draft-btn"]')
  expect(saveBtn).toBeNull()
})

test('post button disabled while canPost=false', async () => {
  const screen = render(<DocStatusRail status="draft" docNumber="НВ-NEW" canPost={false} />)

  const postBtn = screen.container.querySelector('[data-slot="post-btn"]') as HTMLButtonElement
  expect(postBtn.disabled).toBe(true)
})

test('clicking post fires onPost', async () => {
  const onPost = vi.fn()
  const screen = render(<DocStatusRail status="draft" docNumber="НВ-NEW" canPost onPost={onPost} />)

  const postBtn = screen.container.querySelector('[data-slot="post-btn"]') as HTMLButtonElement
  postBtn.click()
  expect(onPost).toHaveBeenCalledTimes(1)
})

test('clicking unpost opens confirm dialog, confirm fires onUnpost', async () => {
  const onUnpost = vi.fn()
  const screen = render(<DocStatusRail status="posted" docNumber="НВ-K01" onUnpost={onUnpost} />)

  const unpostBtn = screen.container.querySelector('[data-slot="unpost-btn"]') as HTMLButtonElement
  unpostBtn.click()

  // Confirm dialog is portalled — query the whole document.
  const confirmBtn = (await new Promise<HTMLButtonElement>((resolve) => {
    requestAnimationFrame(() => {
      const el = screen.container.ownerDocument.querySelector(
        '[data-slot="confirm-dialog-confirm"]',
      ) as HTMLButtonElement
      resolve(el)
    })
  })) as HTMLButtonElement

  expect(confirmBtn).not.toBeNull()
  confirmBtn.click()
  expect(onUnpost).toHaveBeenCalledTimes(1)
})

test('unsaved=true renders the "Не збережено" pill', async () => {
  const screen = render(<DocStatusRail status="draft" docNumber="НВ-NEW" unsaved />)
  await expect.element(screen.getByText('Не збережено')).toBeVisible()
})

test('history items render with timestamp + actor + label', async () => {
  const screen = render(
    <DocStatusRail
      status="posted"
      docNumber="НВ-K01"
      history={[
        { t: '13.05.2026 11:14', actor: 'admin', label: 'Виконано' },
        { t: '13.05.2026 11:00', actor: 'tab-001', label: 'Створено' },
      ]}
    />,
  )

  await expect.element(screen.getByText('Виконано')).toBeVisible()
  await expect.element(screen.getByText('Створено')).toBeVisible()
  await expect.element(screen.getByText(/13\.05\.2026 11:14/)).toBeVisible()
  await expect.element(screen.getByText(/tab-001/)).toBeVisible()
})
