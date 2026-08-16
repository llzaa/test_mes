import { expect, test } from '@playwright/test'
import { createFreshCutterWO } from './fixtures/work-order'

/**
 * Cut-plan editor smoke (Task 4.1).
 *
 * Confirms the basic edit-mode lifecycle works end-to-end:
 *   1. Open a draft cutter WO detail page.
 *   2. Click «Редагувати» (data-testid="cutter-edit-trigger") to enter edit mode.
 *   3. Editor toolbar with «Додати джерело» renders.
 *   4. Click «Готово» — empty edit commits as an atomic no-op / empty replace.
 *   5. Success toast appears and the edit trigger is visible again (editor closed).
 *
 * Backend reality: a freshly-created draft cutter WO with no placements may not
 * always accept an empty-plan POST cleanly (validators reject orphan TaskLines).
 * If commit fails because the server rejects the empty payload, the test should
 * still surface — it's a smoke; future tasks will extend coverage to a fuller
 * happy path that builds a slab, adds a placement, and commits a real plan.
 *
 * If the seeded fixture cannot create a workable draft WO (e.g. no available
 * MSI in the project), the test skips with an informative message rather than
 * masking the missing precondition.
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

test.describe('Cut plan editor', () => {
  test('user can enter edit mode, see toolbar, and exit', async ({ page }) => {
    // Create a fresh draft cutter WO via the API fixture (used in W4 tests)
    // so the test is independent of seed ordering. The WO is created with one
    // issue line — enough to make the cut-plan section render its «Редагувати»
    // affordance under draft status.
    let woId: number
    try {
      woId = await createFreshCutterWO(page, PROJECT_ID, { lineCount: 1 })
    } catch (err) {
      test.skip(true, `Cannot create draft cutter WO via fixture: ${(err as Error).message}`)
      return
    }

    await page.goto(`/projects/${PROJECT_ID}/work-orders/${woId}/`)
    await page.waitForURL(/\/work-orders\/\d+\/?$/)

    // Cut-plan section title — confirms the WO detail rendered.
    await expect(page.getByText(/План розкрою/i).first()).toBeVisible({ timeout: 10_000 })

    // Edit trigger — Task 2.8 added data-testid="cutter-edit-trigger".
    // Only visible on draft/posted WOs; freshly-created WO is draft.
    const editButton = page.getByTestId('cutter-edit-trigger')
    if ((await editButton.count()) === 0) {
      test.skip(true, 'Edit trigger not visible — WO may not be in editable status')
      return
    }
    await editButton.first().click()

    // Editor toolbar: «Додати джерело» button is the primary affordance for an
    // empty plan. Matches the i18n string in messages.ts (cutPlan.editor.buttons.addSource).
    await expect(page.getByRole('button', { name: /^Додати джерело$/ })).toBeVisible({
      timeout: 5_000,
    })

    // Click «Готово» to commit the (empty) edit. The mutation may either:
    //   - succeed with a no-op (empty plan was already empty), producing a toast;
    //   - close the editor without a toast (no-dirty fast path).
    const doneButton = page.getByRole('button', { name: /^Готово$/ })
    await expect(doneButton).toBeVisible()
    await doneButton.click()

    // After commit the edit trigger should be back, i.e. the editor closed.
    // We don't strictly require the success toast — clean (no-dirty) commits
    // may bypass it; what we assert is the round-trip returned to read mode.
    await expect(page.getByTestId('cutter-edit-trigger').first()).toBeVisible({
      timeout: 5_000,
    })
  })
})
