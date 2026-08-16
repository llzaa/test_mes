import { projectsListQuery } from '@/features/projects/queries/projects-query'
import { WoCreatePopover } from '@/features/work-orders/components/wo-create-popover'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { Suspense } from 'react'
import { afterEach, expect, test, vi } from 'vitest'
import { render } from 'vitest-browser-react'

vi.mock('sonner', () => ({ toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() } }))

// Замокати create-хук, щоб перехопити payload (vi.hoisted — vi.mock підіймається).
const { createMutate } = vi.hoisted(() => ({ createMutate: vi.fn() }))
vi.mock('@/features/work-orders/hooks/use-create-wo', () => ({
  useCreateWorkOrder: () => ({ mutate: createMutate, isPending: false }),
}))

function createTestQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false, staleTime: Number.POSITIVE_INFINITY },
      mutations: { retry: false },
    },
  })
}

function wrapper(qc: QueryClient) {
  qc.setQueryData(projectsListQuery().queryKey, [])
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>
      <Suspense fallback={<div>loading</div>}>{children}</Suspense>
    </QueryClientProvider>
  )
}

afterEach(() => {
  vi.clearAllMocks()
})

test('shows the type segmented toggle and sends work_order_type=welder without kerf', async () => {
  const qc = createTestQueryClient()
  const screen = render(<WoCreatePopover projectId={1} />, { wrapper: wrapper(qc) })

  // Відкрити попап.
  await screen.getByText('Створити').click()

  // Обидва типи у перемикачі.
  await expect.element(screen.getByTestId('wo-create-type-cutter')).toBeVisible()
  await expect.element(screen.getByTestId('wo-create-type-welder')).toBeVisible()

  // Обрати «Зварювання» і створити.
  await screen.getByTestId('wo-create-type-welder').click()
  await screen.getByTestId('wo-create-submit').click()

  expect(createMutate).toHaveBeenCalledTimes(1)
  const payload = (createMutate.mock.calls[0]?.[0] as { data: Record<string, unknown> }).data
  expect(payload.work_order_type).toBe('welder')
  // Welder не несе cut-параметрів.
  expect(payload).not.toHaveProperty('kerf_mm')
  expect(payload).not.toHaveProperty('remnant_threshold_mm')
  expect(payload).not.toHaveProperty('allow_join_from_two')
})

test('cutter type injects kerf defaults', async () => {
  const qc = createTestQueryClient()
  const screen = render(<WoCreatePopover projectId={1} />, { wrapper: wrapper(qc) })

  await screen.getByText('Створити').click()
  // Cutter — стан за замовчуванням; одразу submit.
  await screen.getByTestId('wo-create-submit').click()

  expect(createMutate).toHaveBeenCalledTimes(1)
  const payload = (createMutate.mock.calls[0]?.[0] as { data: Record<string, unknown> }).data
  expect(payload.work_order_type).toBe('cutter')
  expect(payload.kerf_mm).toBe('3.00')
})
