import { expect, test, vi } from 'vitest'
import { render } from 'vitest-browser-react'
import { userEvent } from 'vitest/browser'
import { LoginForm } from '../login-form'

// --- Module mock for loginAction -------------------------------------------
// loginAction is the React form action passed to useActionState. We mock the
// module so we can return controlled states without hitting the real API.
// Path is relative to this test file in __tests__/, so two levels up to api/.
vi.mock('../../api/auth-mutations', () => ({
  loginAction: vi.fn(async (_prev: unknown, _formData: FormData) => ({ error: null })),
}))

test('renders email and password inputs', async () => {
  const screen = render(<LoginForm />)
  await expect.element(screen.getByLabelText('Email')).toBeVisible()
  await expect.element(screen.getByLabelText('Пароль')).toBeVisible()
})

test('submit button shows "Увійти" by default', async () => {
  const screen = render(<LoginForm />)
  await expect.element(screen.getByRole('button', { name: 'Увійти' })).toBeVisible()
})

test('email input receives focus on mount', async () => {
  const screen = render(<LoginForm />)
  await expect.element(screen.getByLabelText('Email')).toHaveFocus()
})

test('error message renders when action returns an error', async () => {
  // Override the mock to return an error on this submit
  const { loginAction } = await import('../../api/auth-mutations')
  vi.mocked(loginAction).mockResolvedValueOnce({ error: 'Невірний email або пароль' })

  const screen = render(<LoginForm />)
  const emailInput = screen.getByLabelText('Email')
  const passwordInput = screen.getByLabelText('Пароль')
  const submitBtn = screen.getByRole('button', { name: 'Увійти' })

  await userEvent.fill(emailInput, 'wrong@example.com')
  await userEvent.fill(passwordInput, 'wrongpassword')
  await userEvent.click(submitBtn)

  await expect.element(screen.getByRole('alert')).toBeVisible()
  await expect.element(screen.getByText('Невірний email або пароль')).toBeVisible()
})

test('no error alert shown by default before any submission', async () => {
  const screen = render(<LoginForm />)
  const alerts = screen.container.querySelectorAll('[role="alert"]')
  expect(alerts.length).toBe(0)
})
