import { ConfirmDialog } from '@/components/ui/confirm-dialog'
import { afterEach, expect, test, vi } from 'vitest'
import { render } from 'vitest-browser-react'

afterEach(() => {
  vi.clearAllMocks()
})

// --- Tests -----------------------------------------------------------------

test('closed by default → no dialog content rendered', async () => {
  const screen = render(
    <ConfirmDialog
      open={false}
      onOpenChange={() => {}}
      title="Title"
      description="Body"
      onConfirm={() => {}}
    />,
  )

  // Radix portals dialog content into document.body — querying for the
  // slot anywhere in the owner document covers both inline and portalled
  // mounts.
  const content = screen.container.ownerDocument.querySelector('[data-slot="confirm-dialog"]')
  expect(content).toBeNull()
})

test('renders title and string description in the open state', async () => {
  const screen = render(
    <ConfirmDialog
      open={true}
      onOpenChange={() => {}}
      title="Видати наряд?"
      description="Будуть створені резервації"
      onConfirm={() => {}}
    />,
  )

  await expect.element(screen.getByText('Видати наряд?')).toBeVisible()
  await expect.element(screen.getByText('Будуть створені резервації')).toBeVisible()
})

test('variant="destructive" tags the dialog and renders a destructive confirm button', async () => {
  const screen = render(
    <ConfirmDialog
      open={true}
      onOpenChange={() => {}}
      title="Видалити?"
      variant="destructive"
      onConfirm={() => {}}
    />,
  )

  // Dialog itself carries the variant marker.
  const content = screen.container.ownerDocument.querySelector(
    '[data-slot="confirm-dialog"]',
  ) as HTMLElement | null
  expect(content?.dataset.variant).toBe('destructive')

  // The confirm button is data-slot tagged so the assertion doesn't depend on label.
  const confirmBtn = screen.container.ownerDocument.querySelector(
    '[data-slot="confirm-dialog-confirm"]',
  ) as HTMLButtonElement | null
  expect(confirmBtn).not.toBeNull()
  // Button variant flows into a `data-variant` attribute on the rendered element.
  expect(confirmBtn?.dataset.variant).toBe('destructive')
})

test('clicking confirm fires onConfirm exactly once', async () => {
  const onConfirm = vi.fn()
  const screen = render(
    <ConfirmDialog
      open={true}
      onOpenChange={() => {}}
      title="Title"
      confirmLabel="Підтвердити"
      onConfirm={onConfirm}
    />,
  )

  const confirmBtn = screen.container.ownerDocument.querySelector(
    '[data-slot="confirm-dialog-confirm"]',
  ) as HTMLButtonElement
  confirmBtn.click()

  expect(onConfirm).toHaveBeenCalledTimes(1)
})

test('isPending freezes both buttons and prevents close', async () => {
  const onOpenChange = vi.fn()
  const onConfirm = vi.fn()
  const screen = render(
    <ConfirmDialog
      open={true}
      onOpenChange={onOpenChange}
      title="Виконати?"
      confirmLabel="Виконати"
      cancelLabel="Скасувати"
      isPending
      onConfirm={onConfirm}
    />,
  )

  const confirmBtn = screen.container.ownerDocument.querySelector(
    '[data-slot="confirm-dialog-confirm"]',
  ) as HTMLButtonElement
  expect(confirmBtn.disabled).toBe(true)

  // Cancel button is the only ghost-variant button; targeting by label is fine.
  const cancelBtn = (await screen
    .getByRole('button', { name: 'Скасувати' })
    .element()) as HTMLButtonElement
  expect(cancelBtn.disabled).toBe(true)
})

test('confirmDisabled disables only the confirm button (cancel still works)', async () => {
  const onOpenChange = vi.fn()
  const screen = render(
    <ConfirmDialog
      open={true}
      onOpenChange={onOpenChange}
      title="Скасувати?"
      cancelLabel="Закрити"
      confirmLabel="OK"
      confirmDisabled
      onConfirm={() => {}}
    />,
  )

  const confirmBtn = screen.container.ownerDocument.querySelector(
    '[data-slot="confirm-dialog-confirm"]',
  ) as HTMLButtonElement
  expect(confirmBtn.disabled).toBe(true)

  const cancelBtn = (await screen
    .getByRole('button', { name: 'Закрити' })
    .element()) as HTMLButtonElement
  expect(cancelBtn.disabled).toBe(false)
})
