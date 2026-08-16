import { type Page, expect, test } from '@playwright/test'

/**
 * Phase 2 acceptance — nomenclature tree edit / create / archive flows.
 *
 * Two scenarios closing Phase 17b:
 *   1. Admin opens AddMenu → "Вузол" → fills sheet form → row appears in tree.
 *   2. Admin tries to archive a Material in active use → 409 surfaces a
 *      Ukrainian "використовується…" toast (long-lived) instead of a 204.
 *
 * Both run against the dev backend's seed (`./scripts/dev-reset.sh`) — there
 * is no fixture isolation. Test 1 uses `Date.now()` to avoid collisions on
 * re-runs; test 2 navigates straight to `?node=mat:4`, which the project's
 * seed dump documents as "Профіль 120x5", referenced by part D-15 in Б1-1.
 */

const ADMIN = { email: 'admin@mail.com', password: 'admin' }

async function loginAs(page: Page, creds = ADMIN) {
  await page.goto('/login')
  await page.getByLabel('Email').fill(creds.email)
  await page.getByLabel('Пароль').fill(creds.password)
  await page.getByRole('button', { name: 'Увійти' }).click()
  await page.waitForURL(/\/projects\/?/)
}

test('admin creates new assembly via AddMenu and the row appears in tree', async ({ page }) => {
  await loginAs(page)
  await page.goto('/projects/1/nomenclature/')

  // Open AddMenu → click "Вузол" → URL flips to ?node=new&kind=assembly,
  // and the persistent inspector panel swaps its body to the create form.
  await page.getByRole('button', { name: 'Додати' }).click()
  await page.getByRole('menuitem', { name: /Вузол/ }).click()

  await expect(page).toHaveURL(/node=new/)
  await expect(page).toHaveURL(/kind=assembly/)
  await expect(page.locator('[data-slot="inspector-panel"]')).toBeVisible()

  // Fill required fields. The form uses RHF + Zod with `name` required and
  // `quantity_planned` defaulting to 1 — overriding to a non-default keeps
  // the input under test instead of relying on default-coercion.
  const uniqueName = `E2E Вузол ${Date.now()}`
  await page.getByLabel('Назва').fill(uniqueName)
  await page.getByLabel('Кількість, план.').fill('3')

  // Submit. The form's onSuccess calls `onCreated` → `clear()` on the page,
  // which strips ?node/kind from the URL and closes the sheet. The created
  // row arrives via tree-query invalidation in the mutation hook (T10).
  await page.getByRole('button', { name: 'Зберегти' }).click()

  // Sonner toast — the message comes from messages.bom.forms.common.created
  // ("Створено") set in T13's onSuccess.
  await expect(page.getByText(/Створено|Збережено/i).first()).toBeVisible({ timeout: 5000 })

  // The new row is rendered in the tree at top-level (no parent on creation).
  // We don't assume a specific position; just that *some* asm row contains
  // the unique name we just typed.
  await expect(
    page.locator('[data-row-kind="asm"]').filter({ hasText: uniqueName }).first(),
  ).toBeVisible({ timeout: 5000 })
})

test('archive blocked by active refs surfaces a 409 toast', async ({ page }) => {
  await loginAs(page)
  // Tree only shows assemblies + orphan-parts; Materials never appear as
  // rows. Navigate via URL to a Material the seed reliably has in active
  // use (`mat:4` = MAT-004 / "Профіль 120x5", consumed by part D-15 of Б1-1
  // per the JSON dump captured during T9 normalisation).
  await page.goto('/projects/1/nomenclature/?node=mat:4')

  // Persistent inspector panel — always mounted; assert the body resolved
  // to the material view (MaterialView header reads "Матеріал #4").
  await expect(page.locator('[data-slot="inspector-panel"]')).toBeVisible()
  await expect(page.getByRole('heading', { name: /Матеріал #4/ })).toBeVisible()

  // Inspector header → "Архівувати" (admin-only, gated by isAdmin in T15).
  await page.getByRole('button', { name: 'Архівувати' }).first().click()

  // ConfirmDialog (a second Radix Dialog) appears with destructive variant.
  // Confirm by clicking the dialog's confirm button — slot attribute pins
  // the right element across the two dialogs that are open simultaneously.
  await expect(page.locator('[data-slot="confirm-dialog"]')).toBeVisible()
  await page.locator('[data-slot="confirm-dialog-confirm"]').click()

  // Backend services raise `ValidationError` with a Ukrainian message that
  // starts "Не можна деактивувати: використовується у …". The catch-all
  // clause maps this to a 409 toast via `formatApiError` (T15 wiring).
  await expect(page.getByText(/використовується/i)).toBeVisible({ timeout: 5000 })
})
