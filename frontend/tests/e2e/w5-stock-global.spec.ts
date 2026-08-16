import { test, expect } from '@playwright/test'

const ADMIN = { email: 'admin@mail.com', password: 'admin' }

test.beforeEach(async ({ page }) => {
  await page.goto('/login')
  await page.getByLabel('Email').fill(ADMIN.email)
  await page.getByLabel('Пароль').fill(ADMIN.password)
  await page.getByRole('button', { name: 'Увійти' }).click()
  await page.waitForURL(/\/projects\/?/)
})

test('global stock page loads and shows warehouse strip', async ({ page }) => {
  await page.goto('/stock')
  await expect(page.getByRole('heading', { name: 'Склад' })).toBeVisible()
  await expect(page.getByText('Усі')).toBeVisible()
})
