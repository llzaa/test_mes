import type { Page } from '@playwright/test'

/**
 * Read the Django CSRF token from the page's browser context cookies.
 * Must be called after the test has logged in (csrftoken is set by Django on
 * any response, including the login POST).
 */
async function getCsrfToken(page: Page): Promise<string> {
  const cookies = await page.context().cookies()
  const csrfCookie = cookies.find((c) => c.name === 'csrftoken')
  if (!csrfCookie) {
    throw new Error(
      'csrftoken cookie not found — make sure the test is logged in before calling fixture helpers',
    )
  }
  return csrfCookie.value
}

/**
 * Creates a fresh draft cutter WO with N issue lines for the given project.
 *
 * Uses `page.request` (not the isolated `request` fixture) so it automatically
 * inherits the browser session cookies established by the test's `beforeEach`
 * login step.  Django session auth requires both the `sessionid` cookie AND an
 * `X-CSRFToken` header — we read the `csrftoken` cookie from the page context
 * and forward it.
 *
 * Foreman and MaterialStockItem ids are resolved via API calls (not hardcoded)
 * so the fixture stays correct even if the seed ordering shifts.
 *
 * MSI selection strategy: request up to 50 available MSIs ordered newest-first
 * and pick the OLDEST (last in the list). The oldest MSI is from the initial
 * seed receipt and is never consumed by E2E tests, making it the most stable
 * target for repeated runs.
 *
 * @param page       The Playwright `Page` object from the running test.
 * @param projectId  The project to create the WO in.
 * @param options    `lineCount` — number of issue lines to add (default 1).
 * @returns          The new WO id.
 */
export async function createFreshCutterWO(
  page: Page,
  projectId: number,
  options: { lineCount?: number } = {},
): Promise<number> {
  const { lineCount = 1 } = options
  const csrfToken = await getCsrfToken(page)

  const headers = {
    'Content-Type': 'application/json',
    Accept: 'application/json',
    'X-CSRFToken': csrfToken,
  }

  // --- 1. Resolve a MaterialStockItem id.
  // Fetch up to 50 available MSIs (ordered newest-first by the API) and pick
  // the LAST one — the oldest MSI from the initial seed receipt. The oldest
  // MSIs are from the primary receipt and are never consumed by E2E tests,
  // making this selection stable across repeated runs.
  const msiRes = await page.request.get(
    `/api/projects/${projectId}/material-stock-items?status=available&limit=50`,
    { headers },
  )
  if (!msiRes.ok()) {
    throw new Error(`MSI list failed: ${msiRes.status()} ${await msiRes.text()}`)
  }
  const msiData = (await msiRes.json()) as { items: Array<{ id: number }> }
  if (!msiData.items || msiData.items.length === 0) {
    throw new Error(
      'No available MaterialStockItems found for project — cannot add issue lines to fixture WO',
    )
  }
  // Pick the oldest available MSI (last in the newest-first list).
  const msiId = msiData.items[msiData.items.length - 1].id

  // --- 2. Create the draft cutter WO ---
  const today = new Date().toISOString().slice(0, 10) // YYYY-MM-DD
  const woRes = await page.request.post('/api/work-orders', {
    headers,
    data: {
      project_id: projectId,
      work_order_type: 'cutter',
      work_date: today,
      kerf_mm: '3.00',
      remnant_threshold_mm: 500,
      allow_join_from_two: false,
      notes: `E2E fixture WO ${Date.now()}`,
    },
  })
  if (!woRes.ok()) {
    throw new Error(`WO create failed: ${woRes.status()} ${await woRes.text()}`)
  }
  const woData = (await woRes.json()) as { id: number }
  const woId = woData.id

  // --- 4. Add issue lines ---
  for (let i = 0; i < lineCount; i++) {
    const lineRes = await page.request.post(`/api/work-orders/${woId}/issue-lines`, {
      headers,
      data: {
        material_stock_item_id: msiId,
        quantity: 1,
      },
    })
    if (!lineRes.ok()) {
      throw new Error(`Issue line ${i} create failed: ${lineRes.status()} ${await lineRes.text()}`)
    }
  }

  return woId
}

/**
 * Recalls an issued WO back to draft, releasing its stock reservations.
 *
 * Call this after a test successfully issues a WO to ensure the reserved MSIs
 * are freed for subsequent test runs (test-data-ordering independence).
 * Silent on failure — if recall isn't possible, we don't want to mask the
 * actual test assertion that already passed.
 */
export async function recallWO(page: Page, woId: number): Promise<void> {
  try {
    const csrfToken = await getCsrfToken(page)
    await page.request.post(`/api/work-orders/${woId}/recall`, {
      headers: {
        'Content-Type': 'application/json',
        Accept: 'application/json',
        'X-CSRFToken': csrfToken,
      },
      data: { reason: 'E2E test cleanup — recall after issue assertion' },
    })
  } catch {
    // Swallow — cleanup failure must not mask a passing test assertion.
  }
}
