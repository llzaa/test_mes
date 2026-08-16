import { type Page, expect, test } from '@playwright/test'

/**
 * Phase 3 acceptance — AssemblyComponent CRUD via the React inspector +
 * tree pencil icon. Two scenarios:
 *
 *  1. Admin opens the inspector on a top-level Assembly, clicks "+ Додати
 *     компонент", picks a Part from the combobox, enters a quantity, and
 *     submits. Success toast appears; the picked Part now shows under the
 *     parent Assembly when the row is expanded.
 *
 *  2. Admin expands an Assembly to reveal its components, clicks the pencil
 *     affordance on one of the component rows, edits the quantity, saves.
 *     Success toast appears.
 *
 * Both scenarios run against the dev seed (`./scripts/dev-reset.sh`) and
 * therefore share state with other suites; tests don't make absolute
 * count assertions on rows — they assert the user-visible toast outcome.
 *
 * DnD scenarios are deliberately omitted — pragmatic-drag-and-drop has its
 * own e2e harness, and the move flow is exercised by the unit tests
 * `canDropForAssembly` (use-tree-dnd.canDrop.test.ts) +
 * `applyOptimisticAction` (use-optimistic-tree.test.ts).
 */

const ADMIN = { email: 'admin@mail.com', password: 'admin' }

async function loginAs(page: Page, creds = ADMIN) {
  await page.goto('/login')
  await page.getByLabel('Email').fill(creds.email)
  await page.getByLabel('Пароль').fill(creds.password)
  await page.getByRole('button', { name: 'Увійти' }).click()
  await page.waitForURL(/\/projects\/?/)
}

test('admin adds a component to an Assembly via the modal', async ({ page }) => {
  await loginAs(page)
  await page.goto('/projects/1/nomenclature/')

  // Pick the first top-level Assembly row (data-row-key starts with `asm:`
  // and has aria-level=1 for top-level items). Open it in the inspector.
  const firstAsmRow = page.locator('[data-row-key^="asm:"][aria-level="1"]').first()
  await firstAsmRow.click()

  // The inspector renders the AddComponent button only for admin in view-mode.
  await page.getByRole('button', { name: 'Додати компонент' }).click()

  // The modal title appears.
  await expect(page.getByText('Додати компонент у вузол')).toBeVisible()

  // Open the picker and choose the first option. The combobox trigger has
  // aria-label "Виберіть деталь або вузол…" (set in component-picker.tsx).
  await page.getByRole('combobox', { name: /Виберіть деталь або вузол/ }).click()
  // Wait for the cmdk listbox to render at least one option.
  const firstOption = page.getByRole('option').first()
  await expect(firstOption).toBeVisible()
  await firstOption.click()

  // Set quantity to a unique-ish number to make the row identifiable.
  const qty = Math.floor(Math.random() * 90 + 10) // 10..99
  await page.getByLabel('Кількість').fill(String(qty))

  // Submit and expect the success toast.
  await page.getByRole('button', { name: 'Додати', exact: true }).click()
  await expect(page.getByText('Компонент додано')).toBeVisible()
})

test('admin edits a component quantity via the row pencil', async ({ page }) => {
  await loginAs(page)
  await page.goto('/projects/1/nomenclature/')

  // Expand the first top-level Assembly so its component rows render.
  const firstAsmRow = page.locator('[data-row-key^="asm:"][aria-level="1"]').first()
  await firstAsmRow.getByRole('button', { name: 'Розгорнути' }).click()

  // The first child row that has a pencil affordance — Part / sub-Asm with
  // componentId. Pencil button has aria-label "Редагувати компонент".
  const pencil = page.getByRole('button', { name: 'Редагувати компонент' }).first()
  await expect(pencil).toBeVisible()
  await pencil.click()

  // Edit modal title appears.
  await expect(page.getByText('Редагувати компонент')).toBeVisible()

  // Bump the quantity by 1.
  const qtyInput = page.getByLabel('Кількість')
  const currentValue = (await qtyInput.inputValue()) || '1'
  const next = String(Number(currentValue) + 1)
  await qtyInput.fill(next)

  // Submit and expect the success toast.
  await page.getByRole('button', { name: 'Зберегти' }).click()
  await expect(page.getByText('Збережено')).toBeVisible()
})
