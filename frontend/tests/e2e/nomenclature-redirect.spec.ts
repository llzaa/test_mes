import { expect, test } from '@playwright/test'

const ADMIN = { email: 'admin@mail.com', password: 'admin' }

async function loginAs(page: import('@playwright/test').Page, creds = ADMIN) {
  await page.goto('/login')
  await page.getByLabel('Email').fill(creds.email)
  await page.getByLabel('Пароль').fill(creds.password)
  await page.getByRole('button', { name: 'Увійти' }).click()
  await page.waitForURL(/\/projects\/?/)
}

test('legacy /projects/:id/bom/ redirects to /projects/:id/nomenclature/', async ({ page }) => {
  await loginAs(page)

  await page.goto('/projects/1/bom/')
  await expect(page).toHaveURL(/\/projects\/1\/nomenclature\/?/)
  await expect(page.getByRole('heading', { name: 'Номенклатура' })).toBeVisible()
})

test('sidebar nav link uses Номенклатура label and routes to /nomenclature/', async ({ page }) => {
  await loginAs(page)

  // Land on a project context so the projectItems group is rendered.
  await page.goto('/projects/1/')

  const aside = page.locator('aside')
  const nomenclatureLink = aside.getByRole('link', { name: 'Номенклатура' })
  await expect(nomenclatureLink).toBeVisible()

  await nomenclatureLink.click()
  await expect(page).toHaveURL(/\/projects\/1\/nomenclature\/?/)
  await expect(page.getByRole('heading', { name: 'Номенклатура' })).toBeVisible()

  // Legacy "Структура" label must no longer surface in the sidebar.
  await expect(aside.getByRole('link', { name: 'Структура' })).toHaveCount(0)
})
