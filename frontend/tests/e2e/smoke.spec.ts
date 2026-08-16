import { expect, test } from '@playwright/test'
import { scanA11y } from './axe-helper'

const ADMIN = { email: 'admin@mail.com', password: 'admin' }

async function loginAs(page: import('@playwright/test').Page, creds = ADMIN) {
  await page.goto('/login')
  await page.getByLabel('Email').fill(creds.email)
  await page.getByLabel('Пароль').fill(creds.password)
  await page.getByRole('button', { name: 'Увійти' }).click()
  await page.waitForURL(/\/projects\/?/)
}

test('shell renders on /projects (requires auth)', async ({ page }, testInfo) => {
  await loginAs(page)
  await expect(page.locator('aside')).toBeVisible()
  await expect(page.getByRole('banner')).toBeVisible()
  await expect(page.getByRole('heading', { name: 'Проєкти' })).toBeVisible()

  // axe scan: /projects authenticated shell (sidebar + header + projects table).
  const { violations } = await scanA11y(page, testInfo, 'projects-shell')
  expect(violations).toEqual([])
})

test('login page renders standalone (no shell)', async ({ page }, testInfo) => {
  await page.goto('/login')
  await expect(page.locator('aside')).toHaveCount(0)
  await expect(page.getByRole('heading', { name: 'Увійти' })).toBeVisible()

  // axe scan: /login standalone (no sidebar/header, just the login form).
  const { violations } = await scanA11y(page, testInfo, 'login-standalone')
  expect(violations).toEqual([])
})

test('theme toggle changes data-theme attribute', async ({ page }, testInfo) => {
  await loginAs(page)
  const html = page.locator('html')
  const initialTheme = await html.getAttribute('data-theme')
  await page.getByRole('button', { name: 'Перемкнути тему' }).click()
  await expect(html).not.toHaveAttribute('data-theme', initialTheme ?? '')

  // axe scan after theme toggle — verifies the toggled theme also passes AA.
  const { violations } = await scanA11y(page, testInfo, 'projects-theme-toggled')
  expect(violations).toEqual([])
})

test('click project row navigates to dashboard (golden path #2)', async ({ page }, testInfo) => {
  await loginAs(page)
  // Projects list page: project rows are <TableRow> (rendered as <tr>) with
  // onClick handler. Click the first data row (skip the header row).
  const firstRow = page.getByRole('row').nth(1)
  await expect(firstRow).toBeVisible()
  await firstRow.click()
  // Should navigate to /projects/<id>/
  await page.waitForURL(/\/projects\/\d+\/?$/)
  // Dashboard heading and at least one KPI card should be visible.
  await expect(page.getByRole('heading', { name: 'Дашборд' })).toBeVisible()
  // KPI cards: 4 are rendered. Assert the materials and work-orders KPI card labels.
  // Use locator scoped to main content to avoid colliding with the sidebar nav link "Наряди".
  const main = page.getByRole('main')
  await expect(main.getByText('Матеріалів у BOM')).toBeVisible()
  await expect(main.getByText('Наряди')).toBeVisible()

  // axe scan: project dashboard page (KPI cards, sidebar, header).
  const { violations } = await scanA11y(page, testInfo, 'project-dashboard')
  expect(violations).toEqual([])
})

test('all routes render without 404', async ({ page }) => {
  await loginAs(page)
  const routes = [
    '/login',
    '/projects',
    '/projects/1',
    '/projects/1/bom',
    '/stock',
    '/projects/1/transactions',
    '/projects/1/deficits',
    '/projects/1/receipts',
    '/projects/1/receipts/1',
    '/projects/1/work-orders',
    '/projects/1/work-orders/1',
  ]
  for (const route of routes) {
    await page.goto(route)
    // Auth-gated routes may redirect to /login if session expires mid-loop — not expected
    // after fresh login, but guard against title-based 404 check only.
    expect(await page.title()).not.toContain('404')
  }
})
