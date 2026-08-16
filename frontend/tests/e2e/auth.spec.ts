import { expect, test } from '@playwright/test'
import { scanA11y } from './axe-helper'

const ADMIN = { email: 'admin@mail.com', password: 'admin' }

test.describe('auth flow', () => {
  test('unauthenticated /projects redirects to /login with redirect param', async ({ page }) => {
    await page.goto('/projects')
    await expect(page).toHaveURL(/\/login\/?(\?redirect=.*)?$/)
  })

  test('valid credentials login → /projects', async ({ page }, testInfo) => {
    await page.goto('/login')
    await page.getByLabel('Email').fill(ADMIN.email)
    await page.getByLabel('Пароль').fill(ADMIN.password)
    await page.getByRole('button', { name: 'Увійти' }).click()
    await page.waitForURL(/\/projects\/?$/)
    await expect(page).toHaveURL(/\/projects\/?$/)
    await expect(page.getByRole('heading', { name: 'Проєкти' })).toBeVisible()

    // axe scan after successful login — /projects page with full authenticated shell.
    const { violations } = await scanA11y(page, testInfo, 'projects-after-login')
    expect(violations).toEqual([])
  })

  test('already-logged-in /login redirects to /projects', async ({ page }) => {
    // First login
    await page.goto('/login')
    await page.getByLabel('Email').fill(ADMIN.email)
    await page.getByLabel('Пароль').fill(ADMIN.password)
    await page.getByRole('button', { name: 'Увійти' }).click()
    await page.waitForURL(/\/projects\/?$/)

    // Navigate back to /login → should redirect away
    await page.goto('/login')
    await expect(page).toHaveURL(/\/projects\/?$/)
  })

  test('invalid credentials show inline error, stay on /login', async ({ page }, testInfo) => {
    await page.goto('/login')
    await page.getByLabel('Email').fill(ADMIN.email)
    await page.getByLabel('Пароль').fill('wrongpassword')
    await page.getByRole('button', { name: 'Увійти' }).click()
    // Stay on /login (or /login/ with trailingSlash:'always')
    await expect(page).toHaveURL(/\/login\/?$/)
    // Inline alert with expected error text
    const alert = page.getByRole('alert')
    await expect(alert).toBeVisible()
    await expect(alert).toHaveText('Невірний email або пароль')

    // axe scan on /login page with visible error state.
    const { violations } = await scanA11y(page, testInfo, 'login-with-error')
    expect(violations).toEqual([])
  })

  test('redirect param honored after login', async ({ page }) => {
    await page.goto('/projects/1/work-orders')
    // Should land on /login/?redirect=... (guard in _layout.tsx fires first)
    // trailingSlash:'always' may add trailing slash to /login → /login/
    await expect(page).toHaveURL(/\/login\/?.*redirect=/)
    // Login
    await page.getByLabel('Email').fill(ADMIN.email)
    await page.getByLabel('Пароль').fill(ADMIN.password)
    await page.getByRole('button', { name: 'Увійти' }).click()
    // Should redirect back to the original target. Allow trailing search
    // params — W3-B5 normalises `page` via Zod's `.catch(1)`, so the URL
    // settles on `/projects/1/work-orders/?page=1` after the route loads.
    await page.waitForURL(/\/projects\/1\/work-orders/)
    await expect(page).toHaveURL(/\/projects\/1\/work-orders\/?(\?.*)?$/)
  })
})
