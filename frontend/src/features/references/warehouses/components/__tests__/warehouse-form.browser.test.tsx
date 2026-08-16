import { refKeys } from '@/features/references/api'
import { WarehouseForm } from '@/features/references/warehouses/components/warehouse-form'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  RouterContextProvider,
  createMemoryHistory,
  createRootRoute,
  createRouter,
} from '@tanstack/react-router'
import type { ReactNode } from 'react'
import { Suspense } from 'react'
import { afterEach, expect, test, vi } from 'vitest'
import { render } from 'vitest-browser-react'

// Sonner Toaster is mounted globally in main.tsx; calls without a host are
// no-ops, but the explicit stub keeps headless runs deterministic and lets
// us assert toast calls if a future test needs to.
vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))

// `useNavigate` is the form's only TanStack Router touch-point. Stubbing it
// keeps the test free of full route tree wiring while still exercising the
// post-submit redirect logic in our assertions.
const navigateMock = vi.fn().mockResolvedValue(undefined)
vi.mock('@tanstack/react-router', async () => {
  const actual =
    await vi.importActual<typeof import('@tanstack/react-router')>('@tanstack/react-router')
  return { ...actual, useNavigate: () => navigateMock }
})

// Hoisted mock for the projects-query so the Suspense select inside the
// form resolves to a fixture instead of hitting the real network. Mock must
// live at module top-level; otherwise vi.mock hoisting moves it above
// `PROJECT_FIXTURE` and TDZ-throws at evaluation time.
vi.mock('@/features/projects/queries/projects-query', () => ({
  projectsListQuery: () => ({
    queryKey: ['references', 'list-projects'],
    queryFn: async () => [
      {
        id: 1,
        code: 'KOZV',
        name: 'Kozivka',
        customer_name: 'Customer',
        notes: '',
        is_active: true,
        created_at: '2026-01-01T00:00:00.000Z',
      },
    ],
    staleTime: Number.POSITIVE_INFINITY,
  }),
}))

// --- Fixtures --------------------------------------------------------------

const PROJECT_FIXTURE = {
  id: 1,
  code: 'KOZV',
  name: 'Kozivka',
  customer_name: 'Customer',
  notes: '',
  is_active: true,
  created_at: '2026-01-01T00:00:00.000Z',
}

const USER_FIXTURE = {
  id: 2,
  tab_no: '042',
  full_name: 'Doe John',
  first_name: 'John',
  last_name: 'Doe',
  patronymic: '',
  email: null,
  is_active: true,
  is_staff: false,
  position_id: null,
  position_code: null,
  position_name: null,
}

// --- Helpers ---------------------------------------------------------------

function createTestQueryClient() {
  const qc = new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: Number.POSITIVE_INFINITY },
      mutations: { retry: false },
    },
  })
  // Seed projects + users so the form's Suspense selects resolve without HTTP.
  qc.setQueryData(['references', 'list-projects'], [PROJECT_FIXTURE])
  qc.setQueryData(refKeys.users(), [USER_FIXTURE])
  return qc
}

function createStubRouter() {
  const rootRoute = createRootRoute()
  return createRouter({
    routeTree: rootRoute,
    history: createMemoryHistory({ initialEntries: ['/'] }),
    trailingSlash: 'always',
  })
}

function withProviders(qc: QueryClient) {
  const router = createStubRouter()
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>
      <RouterContextProvider router={router}>
        <Suspense fallback={<div>loading…</div>}>{children}</Suspense>
      </RouterContextProvider>
    </QueryClientProvider>
  )
}

afterEach(() => {
  vi.restoreAllMocks()
  navigateMock.mockClear()
})

// --- Tests -----------------------------------------------------------------

test('renders required text fields with proper labels', async () => {
  const qc = createTestQueryClient()
  const screen = render(<WarehouseForm mode="create" />, { wrapper: withProviders(qc) })

  await expect.element(screen.getByLabelText(/Код/i)).toBeVisible()
  await expect.element(screen.getByLabelText(/^Назва$/i)).toBeVisible()
})

test('submits a new warehouse with valid payload', async () => {
  const fetchSpy = vi.spyOn(window, 'fetch').mockResolvedValue(
    new Response(
      JSON.stringify({
        id: 99,
        code: 'W-T1',
        name: 'Test',
        project_id: null,
        responsible_id: 2,
        notes: '',
        is_active: true,
        created_at: '2026-05-22T00:00:00.000Z',
        updated_at: '2026-05-22T00:00:00.000Z',
      }),
      { status: 201, headers: { 'Content-Type': 'application/json' } },
    ),
  )

  const qc = createTestQueryClient()
  const screen = render(<WarehouseForm mode="create" />, { wrapper: withProviders(qc) })

  // Fill the two required string fields. Code/Name placeholders are not
  // localised — querying by label is the stable contract.
  const codeInput = screen.getByLabelText(/Код/i)
  const nameInput = screen.getByLabelText(/^Назва$/i)
  await codeInput.fill('W-T1')
  await nameInput.fill('Test')

  // Pick the responsible user via the real user-interaction API so the test
  // exercises what an actual user does (Vitest browser-mode contract).
  await screen.getByLabelText(/Відповідальний/i).selectOptions(String(USER_FIXTURE.id))

  await screen.getByRole('button', { name: /^Зберегти$/i }).click()

  await vi.waitFor(() => {
    const postCalls = fetchSpy.mock.calls.filter((call) => {
      const init = call[1] as RequestInit | undefined
      const url = typeof call[0] === 'string' ? call[0] : (call[0] as URL).toString()
      return init?.method === 'POST' && url.includes('/api/catalog/warehouses')
    })
    expect(postCalls.length).toBeGreaterThanOrEqual(1)
  })

  // Inspect the POST payload — required fields propagated correctly.
  const postedCall = fetchSpy.mock.calls.find((call) => {
    const init = call[1] as RequestInit | undefined
    const url = typeof call[0] === 'string' ? call[0] : (call[0] as URL).toString()
    return init?.method === 'POST' && url.includes('/api/catalog/warehouses')
  })
  expect(postedCall).toBeTruthy()
  const body = JSON.parse((postedCall?.[1] as RequestInit | undefined)?.body as string)
  expect(body.code).toBe('W-T1')
  expect(body.name).toBe('Test')
  expect(body.responsible_id).toBe(USER_FIXTURE.id)
  // ADR-0006: warehouse більше не має project — поля немає в payload.
  expect(body).not.toHaveProperty('project_id')

  // After a successful create the form redirects back to the warehouses list.
  // `goBack()` fires only after the awaited mutation resolves, so wait for it.
  await vi.waitFor(() => {
    expect(navigateMock).toHaveBeenCalled()
  })
})

test('shows validation error when code is empty', async () => {
  const qc = createTestQueryClient()
  const screen = render(<WarehouseForm mode="create" />, { wrapper: withProviders(qc) })

  // Submit with all fields empty — Zod should reject `code` first.
  await screen.getByRole('button', { name: /^Зберегти$/i }).click()

  await expect.element(screen.getByText(/Код обовʼязковий/)).toBeVisible()
})
