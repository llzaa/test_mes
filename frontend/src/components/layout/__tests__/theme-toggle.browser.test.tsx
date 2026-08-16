import { ThemeProvider } from '@/components/layout/theme-provider'
import { ThemeToggle } from '@/components/layout/theme-toggle'
import { afterEach, expect, test, vi } from 'vitest'
import { render } from 'vitest-browser-react'
import { userEvent } from 'vitest/browser'

// next-themes sets data-theme on <html>. Clean up after each test so
// residual attributes don't bleed into the next run.
afterEach(() => {
  document.documentElement.removeAttribute('data-theme')
  vi.restoreAllMocks()
  // Clear the stored theme so ThemeProvider resets to defaultTheme
  try {
    localStorage.removeItem('theme')
  } catch {
    /* noop */
  }
})

function renderToggle() {
  return render(
    <ThemeProvider>
      <ThemeToggle />
    </ThemeProvider>,
  )
}

test('renders a button with the correct accessible label', async () => {
  const screen = renderToggle()
  const btn = screen.getByRole('button', { name: 'Перемкнути тему' })
  await expect.element(btn).toBeVisible()
})

test('Moon icon is shown in the initial dark theme (default)', async () => {
  const screen = renderToggle()
  const btn = screen.getByRole('button', { name: 'Перемкнути тему' })
  await expect.element(btn).toBeVisible()
  // ThemeToggle renders a single icon for the *current* theme — Moon when
  // resolvedTheme === 'dark' (MES default).
  await vi.waitFor(() => {
    const moonIcon = btn.element().querySelector('svg.lucide-moon')
    expect(moonIcon).toBeTruthy()
  })
  const sunIcon = btn.element().querySelector('svg.lucide-sun')
  expect(sunIcon).toBeNull()
})

test('clicking the button toggles theme from dark to light', async () => {
  const screen = renderToggle()
  const btn = screen.getByRole('button', { name: 'Перемкнути тему' })

  // Wait for ThemeProvider to apply defaultTheme="dark"
  await vi.waitFor(() => {
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark')
  })

  await userEvent.click(btn)

  await vi.waitFor(
    () => {
      expect(document.documentElement.getAttribute('data-theme')).toBe('light')
    },
    { timeout: 3000 },
  )
})

test('clicking twice cycles back to dark theme', async () => {
  const screen = renderToggle()
  const btn = screen.getByRole('button', { name: 'Перемкнути тему' })

  await vi.waitFor(() => {
    expect(document.documentElement.getAttribute('data-theme')).toBe('dark')
  })

  await userEvent.click(btn)
  await vi.waitFor(
    () => {
      expect(document.documentElement.getAttribute('data-theme')).toBe('light')
    },
    { timeout: 3000 },
  )

  await userEvent.click(btn)
  await vi.waitFor(
    () => {
      expect(document.documentElement.getAttribute('data-theme')).toBe('dark')
    },
    { timeout: 3000 },
  )
})
