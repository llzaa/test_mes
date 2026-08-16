import { expect, test } from '@playwright/test'

const ADMIN = { email: 'admin@mail.com', password: 'admin' }

test.beforeEach(async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('Email').fill(ADMIN.email)
  await page.getByLabel('Пароль').fill(ADMIN.password)
  await page.getByRole('button', { name: 'Увійти' }).click()
  await page.waitForURL(/\/projects\/?/)
})

test('user opens stock-movements report and switches preset', async ({ page }) => {
  // Use far-future period so zero rows are returned — avoids drill_url Link render issues
  // with any seeded/manual-test data that may exist in the DB.
  // Far-future period ensures zero rows → no drill_url Links rendered, deterministic across DB states.
  await page.goto('/reports/stock-movements/?period_from=2099-01-01&period_to=2099-12-31')

  await expect(page.getByRole('heading', { name: 'Склад: рух і залишки' })).toBeVisible()

  // Verify all preset tabs are present
  await expect(page.getByRole('tab', { name: 'По складах' })).toBeVisible()
  await expect(page.getByRole('tab', { name: 'По матеріалах' })).toBeVisible()
  await expect(page.getByRole('tab', { name: 'По проєктах' })).toBeVisible()

  // Click «По матеріалах» and verify URL updates
  await page.getByRole('tab', { name: 'По матеріалах' }).click()
  await expect(page).toHaveURL(/preset=by_material/)
})
