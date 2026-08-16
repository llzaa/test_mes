import { projectsListQuery } from '@/features/projects/queries/projects-query'
import { type WarehouseOut, refKeys } from '@/features/references/api'
import {
  TransferForm,
  type TransferFormHeaderValues,
} from '@/features/transfers/components/transfer-form'
import type { ProjectSchema } from '@/lib/api/generated/types.ts/projectSchema'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import {
  RouterContextProvider,
  createMemoryHistory,
  createRootRoute,
  createRouter,
} from '@tanstack/react-router'
import React, { Suspense } from 'react'
import type { ReactNode } from 'react'
import { afterEach, expect, test, vi } from 'vitest'
import { render } from 'vitest-browser-react'

// --- Fixtures --------------------------------------------------------------

const W_SRC: WarehouseOut = {
  id: 1,
  code: 'W-SRC',
  name: 'Склад джерело',
  responsible_id: 1,
  notes: '',
  is_active: true,
  created_at: '2026-05-22T00:00:00.000Z',
  updated_at: '2026-05-22T00:00:00.000Z',
}

const W_DEST: WarehouseOut = {
  id: 2,
  code: 'W-DEST',
  name: 'Склад призначення',
  responsible_id: 1,
  notes: '',
  is_active: true,
  created_at: '2026-05-22T00:00:00.000Z',
  updated_at: '2026-05-22T00:00:00.000Z',
}

const P_1: ProjectSchema = {
  id: 100,
  code: 'PRJ-100',
  name: 'Проєкт 100',
  customer_name: '',
  notes: '',
  is_active: true,
  created_at: '2026-05-22T00:00:00.000Z',
}

// --- Helpers ---------------------------------------------------------------

function createQc() {
  const qc = new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: Number.POSITIVE_INFINITY },
      mutations: { retry: false },
    },
  })
  qc.setQueryData(refKeys.warehouses(), [W_SRC, W_DEST])
  qc.setQueryData(projectsListQuery().queryKey, [P_1])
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

function Harness({
  initial,
  onValuesChange,
}: {
  initial: TransferFormHeaderValues
  onValuesChange?: (next: TransferFormHeaderValues) => void
}) {
  const [values, setValues] = React.useState<TransferFormHeaderValues>(initial)
  return (
    <TransferForm
      values={values}
      onChange={(patch) => {
        const next = { ...values, ...patch }
        setValues(next)
        onValuesChange?.(next)
      }}
    />
  )
}

afterEach(() => {
  vi.restoreAllMocks()
})

// --- Tests -----------------------------------------------------------------

test('renders source/dest warehouse selects with active warehouses', async () => {
  const qc = createQc()
  const screen = render(
    <Harness
      initial={{
        source_warehouse_id: null,
        destination_warehouse_id: null,
        target_project_id: null,
        transfer_date: '2026-05-22',
        notes: '',
      }}
    />,
    { wrapper: withProviders(qc) },
  )
  // Source select shows W-SRC option
  const sourceTrigger = screen.container.querySelector('#transfer-source-warehouse')
  expect(sourceTrigger).not.toBeNull()
  ;(sourceTrigger as HTMLElement).click()
  await expect.element(screen.getByText(/W-SRC/)).toBeVisible()
  await expect.element(screen.getByText(/W-DEST/)).toBeVisible()
})

test('same source and destination warehouse is allowed (ADR-0006 project-only move)', async () => {
  const qc = createQc()
  const screen = render(
    <Harness
      initial={{
        source_warehouse_id: W_SRC.id,
        destination_warehouse_id: W_SRC.id, // same — now valid (project-only re-stamp)
        target_project_id: null,
        transfer_date: '2026-05-22',
        notes: '',
      }}
    />,
    { wrapper: withProviders(qc) },
  )
  // No same-warehouse error message — the constraint was removed.
  expect(screen.container.textContent ?? '').not.toContain('мають відрізнятися')
})

test('renders a nullable target-project picker', async () => {
  const qc = createQc()
  const screen = render(
    <Harness
      initial={{
        source_warehouse_id: W_SRC.id,
        destination_warehouse_id: W_DEST.id,
        target_project_id: null,
        transfer_date: '2026-05-22',
        notes: '',
      }}
    />,
    { wrapper: withProviders(qc) },
  )
  const projectTrigger = screen.container.querySelector('#transfer-target-project')
  expect(projectTrigger).not.toBeNull()
  ;(projectTrigger as HTMLElement).click()
  await expect.element(screen.getByText(/Без проєкту/).first()).toBeVisible()
  await expect.element(screen.getByText(/PRJ-100/)).toBeVisible()
})
