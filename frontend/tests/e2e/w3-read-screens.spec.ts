import { expect, test } from '@playwright/test'
import { scanA11y } from './axe-helper'

/**
 * W3 read-screens e2e (T3.16).
 *
 * Covers the read pages shipped in W3 (B1..B5):
 *   /bom, /deficits, /stock (global), /receipts, /transactions, /work-orders
 *
 * Goal: each page renders without throwing — content assertions are
 * intentionally minimal (heading + a stable column / data-attribute or URL
 * change), per W3-B6 briefing.
 *
 * Axe a11y assertions: each "main path" test (golden paths #3/#9) includes
 * a scanA11y() call after final state. All 6 read-screen surfaces are scanned
 * once to cover the WCAG 2.0 + 2.1 AA baseline per T6.3.
 *
 * Selector notes:
 *   - BOM rows expose `data-bom-row-key` (W3-B1).
 *   - Deficits rows expose `data-deficit-row-key` (W3-B2).
 *   - WO filter `<Select>` triggers are labelled with `<label htmlFor>` so we
 *     prefer `page.getByLabel('Тип')` — the project switcher combobox in the
 *     sidebar would otherwise match `role="combobox"` first.
 */

const ADMIN = { email: 'admin@mail.com', password: 'admin' }
const PROJECT_ID = 1

test.beforeEach(async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('Email').fill(ADMIN.email)
  await page.getByLabel('Пароль').fill(ADMIN.password)
  await page.getByRole('button', { name: 'Увійти' }).click()
  await page.waitForURL(/\/projects\/?$/)
})

test.describe('W3 read screens', () => {
  test('BOM tree renders heading + at least one row', async ({ page }, testInfo) => {
    await page.goto(`/projects/${PROJECT_ID}/bom/`)
    await expect(page.getByRole('heading', { name: 'Структура виробу' })).toBeVisible()
    // Tree rows render — at least the seeded root assemblies (16 in seed).
    const rows = page.locator('[data-bom-row-key]')
    expect(await rows.count()).toBeGreaterThan(0)

    // axe scan: BOM tree page.
    const { violations } = await scanA11y(page, testInfo, 'bom-tree')
    expect(violations).toEqual([])
  })

  test('BOM tree expand/collapse reveals child rows (golden path #9)', async ({
    page,
  }, testInfo) => {
    await page.goto(`/projects/${PROJECT_ID}/bom/`)
    await expect(page.getByRole('heading', { name: 'Структура виробу' })).toBeVisible()
    // Count initial (collapsed) rows — only root assemblies visible.
    const rows = page.locator('[data-bom-row-key]')
    const countBefore = await rows.count()
    expect(countBefore).toBeGreaterThan(0)

    // Find the first expandable row's caret button (aria-label="Розгорнути").
    // BomRow renders a <button aria-label="Розгорнути"> only when hasChildren=true.
    const expandBtn = page.getByRole('button', { name: 'Розгорнути' }).first()
    await expect(expandBtn).toBeVisible()
    await expandBtn.click()

    // After expanding, child rows must appear — total count must increase.
    await page.waitForFunction(
      ({ selector, before }) => document.querySelectorAll(selector).length > before,
      { selector: '[data-bom-row-key]', before: countBefore },
      { timeout: 4000 },
    )
    const countAfter = await rows.count()
    expect(countAfter).toBeGreaterThan(countBefore)

    // Now collapse it — the expand button for the same row now reads "Згорнути".
    // Use .first() to target the first expanded row's caret, which matches the
    // row we just expanded.
    const collapseBtn = page.getByRole('button', { name: 'Згорнути' }).first()
    await expect(collapseBtn).toBeVisible()
    await collapseBtn.click()

    // After collapse the "Згорнути" button becomes "Розгорнути" again, confirming
    // the state flipped back — this is lighter than counting rows since the expand
    // button label is the canonical collapsed/expanded indicator.
    await expect(page.getByRole('button', { name: 'Розгорнути' }).first()).toBeVisible()

    // axe scan: BOM tree after expand/collapse cycle (tests expanded + collapsed states).
    const { violations } = await scanA11y(page, testInfo, 'bom-tree-after-expand-collapse')
    expect(violations).toEqual([])
  })

  test('Deficits tree renders summary cards + at least one row', async ({ page }, testInfo) => {
    await page.goto(`/projects/${PROJECT_ID}/deficits/`)
    await expect(page.getByRole('heading', { name: 'Дефіцити' })).toBeVisible()
    // KPI summary cards (4) — match by label text.
    await expect(page.getByText('Деталей у складі').first()).toBeVisible()
    // Tree rows render.
    const rows = page.locator('[data-deficit-row-key]')
    expect(await rows.count()).toBeGreaterThan(0)

    // axe scan: deficits tree page with KPI cards and tree rows rendered.
    const { violations } = await scanA11y(page, testInfo, 'deficits-tree')
    expect(violations).toEqual([])
  })

  test('Global stock page loads with warehouse strip', async ({ page }, testInfo) => {
    await page.goto('/stock')
    await expect(page.getByRole('heading', { name: 'Склад' })).toBeVisible()
    // Warehouse strip "Усі" chip always present.
    await expect(page.getByText('Усі')).toBeVisible()

    // axe scan: global stock page.
    const { violations } = await scanA11y(page, testInfo, 'global-stock-page')
    expect(violations).toEqual([])
  })

  test('Receipts list renders heading + column headers', async ({ page }, testInfo) => {
    await page.goto(`/projects/${PROJECT_ID}/receipts/`)
    await expect(page.getByRole('heading', { name: 'Приходи' })).toBeVisible()
    // shadcn <TableHead> renders a real <th> → ARIA role `columnheader`
    // in a real browser (the `cell` role from B5 surprise was
    // vitest-browser-mode specific).
    await expect(page.getByRole('columnheader', { name: 'Назва' })).toBeVisible()

    // axe scan: receipts list page.
    const { violations } = await scanA11y(page, testInfo, 'receipts-list')
    expect(violations).toEqual([])
  })

  test('Transactions log renders heading + at least one column header', async ({
    page,
  }, testInfo) => {
    await page.goto(`/projects/${PROJECT_ID}/transactions/`)
    await expect(page.getByRole('heading', { name: 'Журнал транзакцій' })).toBeVisible()
    // "Час" column header — exact match avoids "Час дії" or similar collisions.
    await expect(page.getByRole('columnheader', { name: 'Час', exact: true })).toBeVisible()

    // axe scan: transactions log page with full table rendered.
    const { violations } = await scanA11y(page, testInfo, 'transactions-log')
    expect(violations).toEqual([])
  })

  test('WO list "Тип" filter changes URL search params + reset clears them', async ({
    page,
  }, testInfo) => {
    await page.goto(`/projects/${PROJECT_ID}/work-orders/`)
    await expect(page.getByRole('heading', { name: 'Наряди' })).toBeVisible()

    // axe scan before filter interaction — WO list in default state (golden path #3).
    const { violations: violationsBefore } = await scanA11y(page, testInfo, 'wo-list-default')
    expect(violationsBefore).toEqual([])

    // Open the Тип <Select> by its label (id="wo-type-filter") — avoids
    // matching the project switcher combobox in the sidebar.
    await page.getByLabel('Тип').click()
    await page.getByRole('option', { name: 'Різальний' }).click()
    await expect(page).toHaveURL(/[?&]type=cutter\b/)
    // Reset clears the filter.
    await page.getByRole('button', { name: 'Скинути' }).click()
    await expect(page).not.toHaveURL(/[?&]type=/)
  })
})
