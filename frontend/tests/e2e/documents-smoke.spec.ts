import { expect, test } from '@playwright/test'

const ADMIN = { email: 'admin@mail.com', password: 'admin' }

async function loginAs(page: import('@playwright/test').Page, creds = ADMIN) {
  await page.goto('/login')
  await page.getByLabel('Email').fill(creds.email)
  await page.getByLabel('Пароль').fill(creds.password)
  await page.getByRole('button', { name: 'Увійти' }).click()
  await page.waitForURL(/\/projects\/?/)
}

/**
 * Smoke tests for ADR-0003 Iter 2 global document pages.
 *
 * Each spec:
 *   1. opens the global list,
 *   2. verifies title + table presence,
 *   3. clicks the first row,
 *   4. verifies the editor (DocEditorShell h1 + status badge) loads.
 *
 * No mutations — those land in dedicated specs per doc when create
 * flows ship. Smoke covers the surface that broke during sidebar /
 * router refactor (blank-page Suspense, 404 on missing endpoints,
 * legacy route redirects).
 */

test.describe('Документи — list + editor smoke', () => {
  test.beforeEach(async ({ page }) => {
    await loginAs(page)
  })

  test('Наряди (WO) — global list opens, row navigates to detail', async ({ page }) => {
    await page.goto('/work-orders')
    await expect(page.getByRole('heading', { name: 'Наряди' })).toBeVisible()
    await expect(page.locator('table thead')).toBeVisible()
    const firstNumber = page.locator('tbody a').first()
    await expect(firstNumber).toBeVisible()
    const href = await firstNumber.getAttribute('href')
    expect(href).toMatch(/\/projects\/\d+\/work-orders\/\d+\//)
    await firstNumber.click()
    await expect(page.locator('[data-testid="wo-header-card"]')).toBeVisible()
  })

  test('Видачі в цех (MIN) — global list opens editor shell', async ({ page }) => {
    await page.goto('/material-issues')
    await expect(page.getByRole('heading', { name: 'Видачі в цех' })).toBeVisible()
    const firstRow = page.locator('tbody a').first()
    if ((await firstRow.count()) === 0) test.skip(true, 'no MIN data in dev DB')
    await firstRow.click()
    await expect(page).toHaveURL(/\/material-issues\/\d+\//)
    await expect(page.locator('[data-slot="doc-editor-shell"]')).toBeVisible()
    await expect(page.locator('[data-slot="doc-section"]').first()).toBeVisible()
  })

  test('Звіти працівників (PR) — global list opens editor shell', async ({ page }) => {
    await page.goto('/production-reports')
    await expect(page.getByRole('heading', { name: 'Звіти працівників' })).toBeVisible()
    const firstRow = page.locator('tbody a').first()
    if ((await firstRow.count()) === 0) test.skip(true, 'no PR data in dev DB')
    await firstRow.click()
    await expect(page).toHaveURL(/\/production-reports\/\d+\//)
    await expect(page.locator('[data-slot="doc-editor-shell"]')).toBeVisible()
  })

  test('Прийом з цеху (GR) — global list opens editor shell', async ({ page }) => {
    await page.goto('/goods-receipts')
    await expect(page.getByRole('heading', { name: 'Прийом з цеху' })).toBeVisible()
    const firstRow = page.locator('tbody a').first()
    if ((await firstRow.count()) === 0) test.skip(true, 'no GR data in dev DB')
    await firstRow.click()
    await expect(page).toHaveURL(/\/goods-receipts\/\d+\//)
    await expect(page.locator('[data-slot="doc-editor-shell"]')).toBeVisible()
  })

  test('Прибуткові накладні (SR) — global list opens editor shell', async ({ page }) => {
    await page.goto('/stock-receipts')
    await expect(page.getByRole('heading', { name: 'Прибуткові накладні' })).toBeVisible()
    const firstRow = page.locator('tbody a').first()
    if ((await firstRow.count()) === 0) test.skip(true, 'no SR data in dev DB')
    await firstRow.click()
    await expect(page).toHaveURL(/\/stock-receipts\/\d+\//)
    await expect(page.locator('[data-slot="doc-editor-shell"]')).toBeVisible()
    await expect(page.locator('[data-slot="iter2-dead-fields"]')).toBeVisible()
  })

  test('legacy /projects/$pid/receipts/$srId redirects to /stock-receipts/$srId', async ({
    page,
  }) => {
    const oldUrl = '/projects/1/receipts/1/'
    await page.goto(oldUrl)
    await page.waitForURL(/\/stock-receipts\/\d+\//, { timeout: 5_000 })
    await expect(page.locator('[data-slot="doc-editor-shell"]')).toBeVisible()
  })

  test('sidebar Документи group renders 5 items', async ({ page }) => {
    await page.goto('/projects')
    const docsGroup = page.locator('aside').getByRole('button', { name: 'Документи' })
    await expect(docsGroup).toBeVisible()
    // Documents group is open by default → 4 always-visible (MIN/PR/GR/SR) +
    // Наряди shown unconditionally (links to /work-orders).
    await expect(page.locator('aside').getByRole('link', { name: 'Наряди' })).toBeVisible()
    await expect(page.locator('aside').getByRole('link', { name: 'Видачі в цех' })).toBeVisible()
    await expect(
      page.locator('aside').getByRole('link', { name: 'Звіти працівників' }),
    ).toBeVisible()
    await expect(page.locator('aside').getByRole('link', { name: 'Прийом з цеху' })).toBeVisible()
    await expect(
      page.locator('aside').getByRole('link', { name: 'Прибуткові накладні' }),
    ).toBeVisible()
  })
})
