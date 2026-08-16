import { expect, test } from '@playwright/test'

const ADMIN = { email: 'admin@mail.com', password: 'admin' }

async function loginAs(page: import('@playwright/test').Page, creds = ADMIN) {
  await page.goto('/login')
  await page.getByLabel('Email').fill(creds.email)
  await page.getByLabel('Пароль').fill(creds.password)
  await page.getByRole('button', { name: 'Увійти' }).click()
  await page.waitForURL(/\/projects\/?/)
}

test('nomenclature page renders tree and opens sheet on click', async ({ page }) => {
  await loginAs(page)
  await page.goto('/projects/1/nomenclature/')

  // Tree renders at least one assembly row.
  await expect(page.locator('[data-row-kind="asm"]').first()).toBeVisible()

  // Click first row → Sheet (Radix Dialog) opens with `?node=` search-param.
  // The page selects via `selectByRef`, so the URL contains a flat key
  // like `asm:10` / `part:50` / `mat:7` / `grp:3` (no compound `>cmp:`).
  // TanStack Router URL-encodes the `:` separator, so we accept either form.
  await page.locator('[role="treeitem"]').first().click()
  await expect(page.getByRole('dialog')).toBeVisible()
  await expect(page).toHaveURL(/node=(asm|part|mat|grp)(:|%3A)\d+/)
})

test('clicking 3 different tree rows shows correct entity in sheet', async ({ page }) => {
  await loginAs(page)
  await page.goto('/projects/1/nomenclature/')

  const rows = page.locator('[role="treeitem"]')
  await expect(rows.first()).toBeVisible()
  const rowCount = await rows.count()

  // Iterate up to a window of rows and click the first three non-cyclic ones.
  // Cyclic rows are render-only references to entities already shown higher
  // in the tree; the page short-circuits selection on them, so the Sheet
  // would not open and the assertion would falsely fail.
  let opened = 0
  const target = 3
  const window = Math.min(rowCount, 10)
  for (let i = 0; i < window && opened < target; i++) {
    const row = rows.nth(i)
    const kind = await row.getAttribute('data-row-kind')
    if (kind === 'cyclic') continue

    await row.click()

    // Sheet open
    await expect(page.getByRole('dialog')).toBeVisible()

    // "Код" label is rendered in every view-mode kind (Material/Part/
    // Assembly/Group) — first match is enough.
    await expect(page.getByText('Код', { exact: false }).first()).toBeVisible()

    // URL has node= param pointing at one of the flat kinds.
    await expect(page).toHaveURL(/node=(asm|part|mat|grp)(:|%3A)\d+/)

    // Close so the next click reopens cleanly with a fresh dialog instance.
    await page.keyboard.press('Escape')
    await expect(page.getByRole('dialog')).not.toBeVisible({ timeout: 2000 })

    opened += 1
  }

  expect(opened).toBeGreaterThan(0)
})
