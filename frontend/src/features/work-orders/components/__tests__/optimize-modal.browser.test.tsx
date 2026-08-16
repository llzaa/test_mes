import { OptimizeModal } from '@/features/work-orders/components/optimize-modal'
import type { CurrentOptimizerParams } from '@/features/work-orders/hooks/use-optimize-wo'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import type { ReactNode } from 'react'
import { type MockInstance, afterEach, expect, test, vi } from 'vitest'
import { render } from 'vitest-browser-react'

// Sonner is mounted globally in main.tsx; tests don't need a Toaster — calls
// just become no-ops on a missing host. Stubbing keeps the assertion surface
// to the modal itself.
vi.mock('sonner', () => ({
  toast: { success: vi.fn(), error: vi.fn(), info: vi.fn() },
}))

// --- Fixtures --------------------------------------------------------------

const WO_ID = 42
const WO_NUMBER = 'WO-001'

// Match the form's defaults for kerf/threshold/join so the change-detector
// in `useOptimizeWorkOrder.trigger` registers "no change" when the user
// submits without touching anything (test #5). `kerf_mm` is intentionally
// the string '3.0' to mirror the wire shape (`WorkOrderOut.kerf_mm: string |
// null`); the hook collapses it via `Number(...)` before comparing.
const NO_CHANGE_PARAMS: CurrentOptimizerParams = {
  kerf_mm: '3.0',
  remnant_threshold_mm: 500,
  allow_join_from_two: false,
}

const SAMPLE_PARAMS: CurrentOptimizerParams = {
  kerf_mm: '2.5',
  remnant_threshold_mm: 600,
  allow_join_from_two: true,
}

// --- Helpers ---------------------------------------------------------------

function createTestQueryClient() {
  return new QueryClient({
    defaultOptions: {
      queries: { retry: false },
      mutations: { retry: false },
    },
  })
}

function withQueryClient(qc: QueryClient) {
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={qc}>{children}</QueryClientProvider>
  )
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

afterEach(() => {
  vi.restoreAllMocks()
})

// --- Tests -----------------------------------------------------------------

test('closed by default (open={false}) → no dialog content rendered', async () => {
  const qc = createTestQueryClient()
  const screen = render(
    <OptimizeModal
      open={false}
      onOpenChange={() => {}}
      workOrderId={WO_ID}
      woNumber={WO_NUMBER}
      currentParams={SAMPLE_PARAMS}
    />,
    { wrapper: withQueryClient(qc) },
  )

  // Radix portals dialog content into document.body — querying for the
  // slot anywhere in the owner document covers both inline and portalled
  // mounts.
  const content = screen.container.ownerDocument.querySelector('[data-slot="optimize-modal"]')
  expect(content).toBeNull()
})

test('opens with form fields pre-filled from currentParams', async () => {
  const qc = createTestQueryClient()
  const screen = render(
    <OptimizeModal
      open={true}
      onOpenChange={() => {}}
      workOrderId={WO_ID}
      woNumber={WO_NUMBER}
      currentParams={SAMPLE_PARAMS}
    />,
    { wrapper: withQueryClient(qc) },
  )

  // Title + WO number visible.
  await expect.element(screen.getByText('Запустити оптимізацію розкрою?')).toBeVisible()
  await expect.element(screen.getByText(WO_NUMBER)).toBeVisible()

  // Form fields visible with current values.
  const kerfInput = (await screen.getByLabelText('Ширина пилки (мм)').element()) as HTMLInputElement
  expect(kerfInput.value).toBe('2.5')

  const thresholdInput = (await screen
    .getByLabelText('Поріг залишку (мм)')
    .element()) as HTMLInputElement
  expect(thresholdInput.value).toBe('600')

  // Radix Checkbox keeps state via aria-checked, not the underlying input.
  const checkbox = await screen.getByLabelText('Дозволити склеювання з двох частин').element()
  expect(checkbox.getAttribute('aria-checked')).toBe('true')
})

test('submit with edited values fires PUT update then POST optimize in order', async () => {
  const fetchSpy = vi
    .spyOn(window, 'fetch')
    // PUT /api/work-orders/42 (update)
    .mockResolvedValueOnce(okJsonResponse({ id: WO_ID, number: WO_NUMBER }))
    // POST /api/work-orders/42/optimize (no body returned)
    .mockResolvedValueOnce(new Response(null, { status: 204 }))

  const onOpenChange = vi.fn()
  const qc = createTestQueryClient()

  const screen = render(
    <OptimizeModal
      open={true}
      onOpenChange={onOpenChange}
      workOrderId={WO_ID}
      woNumber={WO_NUMBER}
      currentParams={SAMPLE_PARAMS}
    />,
    { wrapper: withQueryClient(qc) },
  )

  // Edit kerf so the change-detector registers a delta vs currentParams
  // (otherwise the hook short-circuits and only POST optimize fires —
  // see test #5 for that path).
  const kerfInput = (await screen.getByLabelText('Ширина пилки (мм)').element()) as HTMLInputElement
  kerfInput.focus()
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set
  setter?.call(kerfInput, '4')
  kerfInput.dispatchEvent(new Event('input', { bubbles: true }))
  kerfInput.dispatchEvent(new Event('change', { bubbles: true }))

  // Click "Запустити" — the form's submit button.
  await screen.getByRole('button', { name: 'Запустити' }).click()

  // Wait until both the PUT and the POST have been observed.
  await vi.waitFor(() => {
    expect(fetchSpy).toHaveBeenCalledTimes(2)
  })

  const updateCalls = findCalls(
    fetchSpy,
    (url, init) => url.includes(`/api/work-orders/${WO_ID}`) && init?.method === 'PUT',
  )
  const optimizeCalls = findCalls(
    fetchSpy,
    (url, init) => url.includes(`/api/work-orders/${WO_ID}/optimize`) && init?.method === 'POST',
  )
  expect(updateCalls.length).toBe(1)
  expect(optimizeCalls.length).toBe(1)

  // Order: update was called before optimize.
  const updateIdx = fetchSpy.mock.calls.findIndex((c) => {
    const u = typeof c[0] === 'string' ? c[0] : (c[0] as URL).toString()
    return (
      u.includes(`/api/work-orders/${WO_ID}`) &&
      !u.includes('/optimize') &&
      (c[1] as RequestInit | undefined)?.method === 'PUT'
    )
  })
  const optimizeIdx = fetchSpy.mock.calls.findIndex((c) => {
    const u = typeof c[0] === 'string' ? c[0] : (c[0] as URL).toString()
    return (
      u.includes(`/api/work-orders/${WO_ID}/optimize`) &&
      (c[1] as RequestInit | undefined)?.method === 'POST'
    )
  })
  expect(updateIdx).toBeGreaterThanOrEqual(0)
  expect(optimizeIdx).toBeGreaterThan(updateIdx)

  // Update body carries the edited kerf + the unchanged threshold/join.
  const updateInit = updateCalls[0]?.init
  expect(updateInit?.body).toBeTruthy()
  const updateBody = JSON.parse(String(updateInit?.body))
  expect(updateBody.kerf_mm).toBe(4)
  expect(updateBody.remnant_threshold_mm).toBe(600)
  expect(updateBody.allow_join_from_two).toBe(true)

  // Modal closes on success.
  await vi.waitFor(() => {
    expect(onOpenChange).toHaveBeenCalledWith(false)
  })
})

test('submit without changing params skips PUT and only fires POST optimize', async () => {
  const fetchSpy = vi
    .spyOn(window, 'fetch')
    // Only one fetch should fire (optimize) — but allow a second buffer in
    // case a regression slips through, so the assertions detect it.
    .mockResolvedValueOnce(new Response(null, { status: 204 }))
    .mockResolvedValueOnce(new Response(null, { status: 204 }))

  const qc = createTestQueryClient()
  const screen = render(
    <OptimizeModal
      open={true}
      onOpenChange={() => {}}
      workOrderId={WO_ID}
      woNumber={WO_NUMBER}
      currentParams={NO_CHANGE_PARAMS}
    />,
    { wrapper: withQueryClient(qc) },
  )

  // Submit without touching anything — defaults already match
  // NO_CHANGE_PARAMS so the change-detector should skip the PUT.
  await screen.getByRole('button', { name: 'Запустити' }).click()

  await vi.waitFor(() => {
    const optimizeHits = findCalls(
      fetchSpy,
      (url, init) => url.includes(`/api/work-orders/${WO_ID}/optimize`) && init?.method === 'POST',
    )
    expect(optimizeHits.length).toBe(1)
  })

  // No PUT call at any URL.
  const updateHits = findCalls(fetchSpy, (_url, init) => init?.method === 'PUT')
  expect(updateHits.length).toBe(0)
})

test('while pending → form replaced by spinner; cancel button removed from DOM', async () => {
  // Hold the optimize fetch open; the PUT is skipped (no-change defaults).
  let resolveOptimize!: (res: Response) => void
  const optimizePromise = new Promise<Response>((resolve) => {
    resolveOptimize = resolve
  })
  vi.spyOn(window, 'fetch').mockReturnValueOnce(optimizePromise)

  const qc = createTestQueryClient()
  const screen = render(
    <OptimizeModal
      open={true}
      onOpenChange={() => {}}
      workOrderId={WO_ID}
      woNumber={WO_NUMBER}
      currentParams={NO_CHANGE_PARAMS}
    />,
    { wrapper: withQueryClient(qc) },
  )

  await screen.getByRole('button', { name: 'Запустити' }).click()

  // Spinner stage is mounted.
  await vi.waitFor(() => {
    const running = screen.container.ownerDocument.querySelector('[data-slot="optimize-running"]')
    expect(running).not.toBeNull()
  })

  // Cancel button is *removed* (the entire form is unmounted in spinner stage).
  const cancelButtons = Array.from(
    screen.container.ownerDocument.querySelectorAll('button'),
  ).filter((b) => b.textContent?.trim() === 'Скасувати')
  expect(cancelButtons.length).toBe(0)

  // Resolve the optimize call so the dialog tears down cleanly between tests.
  resolveOptimize(new Response(null, { status: 204 }))
})

test('validation: negative kerf blocks submit and no fetch fires', async () => {
  const fetchSpy = vi.spyOn(window, 'fetch').mockResolvedValue(new Response(null, { status: 204 }))

  const qc = createTestQueryClient()
  const screen = render(
    <OptimizeModal
      open={true}
      onOpenChange={() => {}}
      workOrderId={WO_ID}
      woNumber={WO_NUMBER}
      currentParams={SAMPLE_PARAMS}
    />,
    { wrapper: withQueryClient(qc) },
  )

  // Set kerf to -1 by clearing then typing.
  const kerfInput = (await screen.getByLabelText('Ширина пилки (мм)').element()) as HTMLInputElement
  kerfInput.focus()
  kerfInput.select()
  // Programmatic value-set + bubbled input event so RHF picks it up; the
  // real-browser keyboard route is flaky for `-` because spinners may
  // intercept the minus key on `type=number` inputs in some browsers.
  const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value')?.set
  setter?.call(kerfInput, '-1')
  kerfInput.dispatchEvent(new Event('input', { bubbles: true }))
  kerfInput.dispatchEvent(new Event('change', { bubbles: true }))

  await screen.getByRole('button', { name: 'Запустити' }).click()

  // Inline error visible.
  await expect.element(screen.getByRole('alert')).toBeVisible()

  // No network call fired.
  expect(fetchSpy).not.toHaveBeenCalled()
})
