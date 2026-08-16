import { WoDeleteDialog } from '@/features/work-orders/components/wo-delete-dialog'
import { getAppsWorkordersApiDeletePreflightQueryKey } from '@/lib/api/generated/endpoints'
import type { DeletePreflightOut } from '@/lib/api/generated/types.ts/deletePreflightOut'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { Suspense } from 'react'
import { type MockInstance, afterEach, expect, test, vi } from 'vitest'
import { render } from 'vitest-browser-react'

// Sonner is mounted globally in main.tsx; tests don't need a Toaster — calls
// just become no-ops on a missing host.
vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))

// `useNavigate` is the only TanStack Router hook the dialog touches. Mock
// the entire module surface used in the consumer file (just `useNavigate`)
// so the test doesn't need a full RouterContextProvider — keeps the setup
// symmetrical with the other dialog tests in this folder.
const navigateMock = vi.fn().mockResolvedValue(undefined)
vi.mock('@tanstack/react-router', () => ({
  useNavigate: () => navigateMock,
}))

// --- Fixtures --------------------------------------------------------------

const WO_ID = 42
const PROJECT_ID = 7

const PREFLIGHT_OK: DeletePreflightOut = {
  can_delete: true,
  blockers: [],
}

const PREFLIGHT_BLOCKED: DeletePreflightOut = {
  can_delete: false,
  blockers: [
    { type: 'posted_material_issue', label: 'Проведених накладних на видачу', count: 2 },
    { type: 'cut_plan_line', label: 'Розкладок у плані розкрою', count: 14 },
  ],
}

// --- Helpers ---------------------------------------------------------------

function createTestQueryClient() {
  return new QueryClient({
    defaultOptions: {
      // staleTime: Infinity → seeded preflight стає авторитетним аж до
      // прямої invalidate-я, тому DeletePreflightBanner ніколи не суспендиться
      // на mount (бо `useSuspenseQuery` бачить кеш). Це утримує тест-юніт у
      // sync-режимі: assertions після `expect.element(...).toBeVisible()`.
      queries: { retry: false, staleTime: Number.POSITIVE_INFINITY },
      mutations: { retry: false },
    },
  })
}

function withQueryClient(qc: QueryClient) {
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>
      <Suspense fallback={<div>loading</div>}>{children}</Suspense>
    </QueryClientProvider>
  )
}

function seedPreflight(qc: QueryClient, workOrderId: number, data: DeletePreflightOut): void {
  qc.setQueryData(getAppsWorkordersApiDeletePreflightQueryKey(workOrderId), data)
}

function okJsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  })
}

type FetchSpy = MockInstance<(input: RequestInfo | URL, init?: RequestInit) => Promise<Response>>

function findCalls(
  fetchSpy: FetchSpy,
  matcher: (url: string, init: RequestInit | undefined) => boolean,
): Array<{ url: string; init: RequestInit | undefined }> {
  return fetchSpy.mock.calls
    .map((call) => {
      const rawUrl = call[0]
      const url = typeof rawUrl === 'string' ? rawUrl : (rawUrl as URL).toString()
      return { url, init: call[1] as RequestInit | undefined }
    })
    .filter(({ url, init }) => matcher(url, init))
}

function queryConfirmButton(screen: { container: { ownerDocument: Document } }): HTMLButtonElement {
  const el = screen.container.ownerDocument.querySelector(
    '[data-slot="wo-delete-confirm"]',
  ) as HTMLButtonElement | null
  if (!el) {
    throw new Error('wo-delete-confirm button not found in DOM')
  }
  return el
}

afterEach(() => {
  vi.restoreAllMocks()
  navigateMock.mockClear()
})

// --- Tests -----------------------------------------------------------------

test('closed by default → no dialog content rendered', () => {
  const qc = createTestQueryClient()
  const screen = render(
    <WoDeleteDialog
      open={false}
      onOpenChange={() => {}}
      workOrderId={WO_ID}
      projectId={PROJECT_ID}
    />,
    { wrapper: withQueryClient(qc) },
  )

  const content = screen.container.ownerDocument.querySelector('[data-slot="wo-delete-dialog"]')
  expect(content).toBeNull()
})

test('can_delete=true → confirm button enabled, no blocker banner', async () => {
  const qc = createTestQueryClient()
  seedPreflight(qc, WO_ID, PREFLIGHT_OK)

  const screen = render(
    <WoDeleteDialog
      open={true}
      onOpenChange={() => {}}
      workOrderId={WO_ID}
      projectId={PROJECT_ID}
    />,
    { wrapper: withQueryClient(qc) },
  )

  // Dialog mounts with the title — also forces a flush so the preflight
  // banner had its mount cycle.
  await expect
    .element(screen.getByText('Видалити наряд на роботу порізки довгомірів?'))
    .toBeVisible()

  // Banner not mounted — `DeletePreflightBanner` returns null when
  // `can_delete === true`.
  const banner = screen.container.ownerDocument.querySelector(
    '[data-slot="wo-delete-preflight-banner"]',
  )
  expect(banner).toBeNull()

  // Confirm button is enabled — preflight resolved OK, mutation idle.
  const confirmBtn = queryConfirmButton(screen)
  expect(confirmBtn.disabled).toBe(false)
})

test('can_delete=false → blocker banner mounts, confirm button disabled', async () => {
  const qc = createTestQueryClient()
  seedPreflight(qc, WO_ID, PREFLIGHT_BLOCKED)

  const screen = render(
    <WoDeleteDialog
      open={true}
      onOpenChange={() => {}}
      workOrderId={WO_ID}
      projectId={PROJECT_ID}
    />,
    { wrapper: withQueryClient(qc) },
  )

  // Banner header + every blocker label + count rendered. Waiting on the
  // localised banner heading guarantees `DeletePreflightBanner` has run its
  // effect to bubble `preflightBlocked = true` to the parent.
  await expect.element(screen.getByText('Видалення заблоковано:')).toBeVisible()
  await expect.element(screen.getByText('• Проведених накладних на видачу (2)')).toBeVisible()
  await expect.element(screen.getByText('• Розкладок у плані розкрою (14)')).toBeVisible()

  // Confirm button is disabled even though the mutation is idle — the
  // parent gate sees `preflightBlocked === true` and forces disabled.
  const confirmBtn = queryConfirmButton(screen)
  expect(confirmBtn.disabled).toBe(true)
})

test('confirm with can_delete=true → DELETE call fires, dialog closes, navigate fired', async () => {
  // First fetch — DELETE work-order. Subsequent calls (background refetch of
  // the preflight after invalidateQueries) return an empty 204 so they don't
  // bleed into the spy assertion or throw network errors.
  const fetchSpy = vi
    .spyOn(window, 'fetch')
    .mockResolvedValueOnce(okJsonResponse({}, 204))
    .mockResolvedValue(okJsonResponse(PREFLIGHT_OK))

  const onOpenChange = vi.fn()
  const qc = createTestQueryClient()
  seedPreflight(qc, WO_ID, PREFLIGHT_OK)

  const screen = render(
    <WoDeleteDialog
      open={true}
      onOpenChange={onOpenChange}
      workOrderId={WO_ID}
      projectId={PROJECT_ID}
    />,
    { wrapper: withQueryClient(qc) },
  )

  // Wait for the dialog to mount, then click confirm.
  await expect
    .element(screen.getByText('Видалити наряд на роботу порізки довгомірів?'))
    .toBeVisible()

  const confirmBtn = queryConfirmButton(screen)
  confirmBtn.click()

  // DELETE goes to /api/work-orders/{id}.
  await vi.waitFor(() => {
    const deleteCalls = findCalls(
      fetchSpy,
      (url, init) => url.includes(`/api/work-orders/${WO_ID}`) && init?.method === 'DELETE',
    )
    expect(deleteCalls.length).toBe(1)
  })

  // Dialog closes on success + navigate сходив на список нарядів проєкту.
  await vi.waitFor(() => {
    expect(onOpenChange).toHaveBeenCalledWith(false)
  })
  await vi.waitFor(() => {
    expect(navigateMock).toHaveBeenCalledWith({
      to: '/projects/$projectId/work-orders/',
      params: { projectId: PROJECT_ID },
      search: { page: 1 },
    })
  })
})
