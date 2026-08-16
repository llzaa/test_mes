import { type WarehouseOut, refKeys } from '@/features/references/api'
import { DestinationWarehouseSelect } from '@/features/references/warehouses/components/destination-warehouse-select'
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

// --- Fixtures --------------------------------------------------------------

const W_A: WarehouseOut = {
  id: 1,
  code: 'W-A',
  name: 'Склад A',
  responsible_id: 1,
  notes: '',
  is_active: true,
  created_at: '2026-05-22T00:00:00.000Z',
  updated_at: '2026-05-22T00:00:00.000Z',
}

const W_B: WarehouseOut = {
  id: 2,
  code: 'W-B',
  name: 'Склад B',
  responsible_id: 1,
  notes: '',
  is_active: true,
  created_at: '2026-05-22T00:00:00.000Z',
  updated_at: '2026-05-22T00:00:00.000Z',
}

const W_C: WarehouseOut = {
  id: 3,
  code: 'W-G',
  name: 'Склад C',
  responsible_id: 1,
  notes: '',
  is_active: true,
  created_at: '2026-05-22T00:00:00.000Z',
  updated_at: '2026-05-22T00:00:00.000Z',
}

const W_INACTIVE: WarehouseOut = {
  id: 4,
  code: 'W-X',
  name: 'Архівний',
  responsible_id: 1,
  notes: '',
  is_active: false,
  created_at: '2026-05-22T00:00:00.000Z',
  updated_at: '2026-05-22T00:00:00.000Z',
}

// --- Helpers ---------------------------------------------------------------

function createQc() {
  const qc = new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: Number.POSITIVE_INFINITY },
      mutations: { retry: false },
    },
  })
  qc.setQueryData(refKeys.warehouses(), [W_A, W_B, W_C, W_INACTIVE])
  return qc
}

function withProviders(qc: QueryClient) {
  const rootRoute = createRootRoute()
  const router = createRouter({
    routeTree: rootRoute,
    history: createMemoryHistory({ initialEntries: ['/'] }),
    trailingSlash: 'always',
  })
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
})

// --- Tests -----------------------------------------------------------------

test('lists all active warehouses regardless of project (ADR-0006)', async () => {
  const onChange = vi.fn()
  const qc = createQc()
  const screen = render(<DestinationWarehouseSelect value={null} onChange={onChange} />, {
    wrapper: withProviders(qc),
  })

  // Open the Radix Select via its trigger.
  await screen.getByRole('combobox').click()

  await expect.element(screen.getByText(/W-A/)).toBeVisible()
  await expect.element(screen.getByText(/W-B/)).toBeVisible()
  await expect.element(screen.getByText(/W-G/)).toBeVisible()
})

test('hides inactive warehouses', async () => {
  const onChange = vi.fn()
  const qc = createQc()
  const screen = render(<DestinationWarehouseSelect value={null} onChange={onChange} />, {
    wrapper: withProviders(qc),
  })

  await screen.getByRole('combobox').click()

  await expect.element(screen.getByText(/W-A/)).toBeVisible()
  expect(screen.container.textContent ?? '').not.toContain('W-X')
})

test('selecting a warehouse calls onChange with its id', async () => {
  const onChange = vi.fn()
  const qc = createQc()
  const screen = render(<DestinationWarehouseSelect value={null} onChange={onChange} />, {
    wrapper: withProviders(qc),
  })

  await screen.getByRole('combobox').click()
  await screen.getByText(/W-A/).click()

  await vi.waitFor(() => {
    expect(onChange).toHaveBeenCalledWith(W_A.id)
  })
})
