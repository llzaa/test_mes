import AxeBuilder from '@axe-core/playwright'
import type { Page, TestInfo } from '@playwright/test'

/**
 * Run an axe accessibility scan on the current page state.
 *
 * Tags: WCAG 2.0 AA + WCAG 2.1 AA (per W6 brief §7).
 * Attaches the violations JSON to the test report for debugging.
 *
 * @param page     - Playwright Page object
 * @param testInfo - TestInfo from the test fixture (used for attachment)
 * @param label    - Short identifier for the attachment name (defaults to test title)
 */
export async function scanA11y(page: Page, testInfo: TestInfo, label?: string) {
  const results = await new AxeBuilder({ page })
    .withTags(['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa'])
    .analyze()

  await testInfo.attach(`axe-${label ?? testInfo.title}`, {
    body: JSON.stringify(results.violations, null, 2),
    contentType: 'application/json',
  })

  return results
}
